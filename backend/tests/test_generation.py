"""Rédaction du devis : faux Ollama / faux Claude (httpx.MockTransport) + vérifications faites par le code."""
import json
import re

import httpx
import pytest

from app.config import settings
from app.services import devis, llm
from tests.test_auth import auth, inscrire
from tests.test_documents import envoyer, pdf
from tests.test_rag import CATALOGUE, tarifs_txt

DICTEE = "Salle de bain chez M. Martin à Balma, dépose de la baignoire, receveur 120 par 90, paroi vitrée."


def numero(message: str, texte: str) -> int | None:
    """Numéro de l'extrait [n] qui contient ce texte (comme le ferait le modèle)."""
    for n, bloc in re.findall(r"\[(\d+)\] ([^\[]*)", message):
        if texte in bloc:
            return int(n)
    return None


def reponse_modele(message: str, prix_paroi: float = 320.0) -> dict:
    return {
        "titre": "Salle de bain – douche à l'italienne",
        "client": "M. Martin",
        "adresse": "Balma",
        "lignes": [
            {"libelle": "Dépose baignoire et évacuation des gravats", "quantite": 1, "unite": "forfait",
             "prix_unitaire": 280, "source": numero(message, "Depose baignoire")},
            {"libelle": "Receveur extra-plat 120x90 blanc (REC-120)", "quantite": 1, "unite": "u",
             "prix_unitaire": 389, "source": numero(message, "REC-120")},
            {"libelle": "Paroi vitrée fixe 90 cm (PAR-FIX90)", "quantite": 1, "unite": "u",
             "prix_unitaire": prix_paroi, "source": numero(message, "PAR-FIX90")},
            {"libelle": "Robinetterie thermostatique", "quantite": 1, "unite": "u", "prix_unitaire": 0, "source": None},
        ],
        "suggestions": [{"libelle": "Kit étanchéité SPEC", "raison": "Présent dans vos devis de douche"}],
        "taux_tva": 10,
    }


@pytest.fixture
def faux_ollama(monkeypatch):
    """Faux serveur Ollama ; garde les requêtes reçues pour les vérifier."""
    recu: dict = {"requetes": [], "prix_paroi": 320.0, "reponses_brutes": []}

    def gerer(requete: httpx.Request) -> httpx.Response:
        if requete.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}]})
        corps = json.loads(requete.content)
        recu["requetes"].append(corps)
        if recu["reponses_brutes"]:
            contenu = recu["reponses_brutes"].pop(0)
        else:
            contenu = json.dumps(reponse_modele(corps["messages"][1]["content"], recu["prix_paroi"]))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": contenu}})

    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(settings, "ollama_modele", "qwen2.5:7b")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    return recu


ANCIEN_DEVIS = (
    "Devis 2026-018 M. Durand douche italienne",
    "Receveur extra-plat 120x90 1 u 389,00",
    "Kit etancheite SPEC natte 1 u 145,00",
    "Paroi vitree fixe 90 cm 1 u 320,00",
)


def preparer(client) -> str:
    token = inscrire(client)
    envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE))
    envoyer(client, token, "tarifs.txt", tarifs_txt())
    envoyer(client, token, "devis-durand.pdf", pdf(ANCIEN_DEVIS), categorie="ancien_devis")
    return token


def generer(client, token, texte=DICTEE):
    return client.post("/devis/generer", json={"transcription": texte}, headers=auth(token))


def test_devis_genere_avec_prix_verifies_et_totaux(client, faux_ollama):
    token = preparer(client)
    r = generer(client, token)
    assert r.status_code == 200, r.text
    d = r.json()
    statuts = {l["libelle"][:12]: l["statut"] for l in d["lignes"]}
    assert statuts == {"Dépose baign": "ok", "Receveur ext": "ok", "Paroi vitrée": "ok", "Robinetterie": "a_completer"}
    receveur = d["lignes"][1]
    assert receveur["source"]["nom"] == "catalogue.pdf" and "389" in receveur["source"]["extrait"]
    # Totaux calculés par le code : 280 + 389 + 320 = 989 HT, TVA 10 %
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == (989.0, 98.9, 1087.9)
    assert d["a_revoir"] == 1 and d["moteur"] == "ollama" and d["client"] == "M. Martin"
    assert d["suggestions"] == [{"libelle": "Kit étanchéité SPEC", "raison": "Présent dans « devis-durand.pdf »"}]
    assert d["total_a_verifier"] == 0

    # Ce qui est envoyé au modèle : les extraits numérotés et la dictée, sortie JSON imposée
    envoi = faux_ollama["requetes"][0]
    assert envoi["format"]["required"] and envoi["options"]["temperature"] == 0
    assert "REC-120" in envoi["messages"][1]["content"] and DICTEE in envoi["messages"][1]["content"]


def test_prix_invente_passe_a_verifier(client, faux_ollama):
    faux_ollama["prix_paroi"] = 299.0  # le catalogue dit 320
    token = preparer(client)
    paroi = generer(client, token).json()["lignes"][2]
    assert paroi["statut"] == "a_verifier" and "n'apparaît pas" in paroi["remarque"]
    d = generer(client, token).json()
    # Le prix douteux n'entre pas dans le total : il est chiffré à part
    assert d["total_ht"] == 669.0 and d["total_a_verifier"] == 299.0


def test_reponse_mal_formee_reessayee_puis_erreur(client, faux_ollama):
    token = preparer(client)
    faux_ollama["reponses_brutes"] = ["pas du json"]  # 1er essai raté, 2e bon
    assert generer(client, token).status_code == 200
    faux_ollama["reponses_brutes"] = ["{", "[1, 2]"]
    r = generer(client, token)
    assert r.status_code == 502


def test_verifier_nettoie_la_reponse_du_modele():
    extraits = [{"document_id": "d", "nom": "tarifs", "contexte": "", "contenu": "Pose faïence : 1 240,00 € le lot"}]
    brut = {
        "titre": "", "lignes": [
            {"libelle": "Faïence", "quantite": -3, "unite": "", "prix_unitaire": 1240, "source": 1},
            {"libelle": "Source hors liste", "quantite": 2, "unite": "u", "prix_unitaire": 10, "source": 9},
            {"libelle": "  ", "quantite": 1, "unite": "u", "prix_unitaire": 5, "source": 1},
            "n'importe quoi",
        ],
        "taux_tva": 8, "suggestions": None,
    }
    d = devis.verifier(brut, extraits)
    assert [l["statut"] for l in d["lignes"]] == ["ok", "a_verifier"]
    assert d["lignes"][0]["quantite"] == 1 and d["lignes"][0]["unite"] == "u"
    assert d["taux_tva"] == 10.0 and d["titre"] == "Devis"
    assert d["total_ht"] == 1240.0 and d["total_a_verifier"] == 20.0


def test_petit_modele_bavard_est_cadre():
    """Cas réel avec qwen2.5:7b : suggestions mises en lignes, travaux non dictés, quantités inventées."""
    extraits = [
        {"document_id": "t", "nom": "tarifs.xlsx", "categorie": "tarifs", "contexte": "",
         "contenu": "Pose receveur | forfait | 150\nPose faïence murale | m² | 55\nRecherche de fuite | forfait | 150\nDébouchage canalisation | forfait | 120"},
        {"document_id": "c", "nom": "catalogue.pdf", "categorie": "tarifs", "contexte": "",
         "contenu": "REC-120 Receveur extra-plat 120x90 blanc u 389,00 €"},
        {"document_id": "a", "nom": "Devis Durand.pdf", "categorie": "ancien_devis", "contexte": "",
         "contenu": "Objet : remplacement d'une baignoire par une douche\nDépose baignoire + évacuation des gravats 280,00 €\nKit étanchéité SPEC 145,00 €"},
    ]
    dictee = "Salle de bain chez M. Martin à Balma, dépose de la baignoire, receveur 120 par 90, début en mars."
    brut = {
        "titre": "SDB", "client": "M. Martin", "adresse": "Balma", "taux_tva": 10,
        "lignes": [
            {"libelle": "Receveur extra-plat 120x90 (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389, "source": 2},
            {"libelle": "Pose receveur", "quantite": 1, "unite": "forfait", "prix_unitaire": 150, "source": 1},
            {"libelle": "Receveur extra-plat 120x90 (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389, "source": 2},
            {"libelle": "Pose faïence murale", "quantite": 20, "unite": "m²", "prix_unitaire": 55, "source": 1},
            {"libelle": "Receveur", "quantite": 120, "unite": "u", "prix_unitaire": 389, "source": 2},
            {"libelle": "Suggestion : Recherche de fuite", "quantite": 1, "unite": "forfait", "prix_unitaire": 0, "source": None},
            {"libelle": "Suggestion : Kit étanchéité SPEC", "quantite": 1, "unite": "u", "prix_unitaire": 0, "source": None},
        ],
        "suggestions": [
            {"libelle": "Débouchage canalisation", "raison": "travaux similaires"},
            {"libelle": "Remplacement chauffe-eau électrique", "raison": "travaux similaires"},
            {"libelle": "Évacuation des gravats", "raison": "travaux similaires"},
        ],
    }
    d = devis.verifier(brut, extraits, dictee)
    statuts = [(l["libelle"], l["statut"], l["remarque"]) for l in d["lignes"]]
    assert statuts == [
        ("Receveur extra-plat 120x90 (REC-120)", "ok", None),
        ("Pose receveur", "ok", None),
        ("Pose faïence murale", "a_verifier", "Non cité dans la dictée : à confirmer."),
        ("Receveur", "a_verifier", "Quantité non dictée : à vérifier."),
        # dicté mais oublié par le modèle : jamais perdu
        ("Dépose de la baignoire", "a_completer", "Dicté, mais aucun prix trouvé dans vos documents : à compléter."),
    ]
    # Total : seulement le vérifié (389 + 150) ; le reste est chiffré à part
    assert d["total_ht"] == 539.0 and d["total_a_verifier"] == 20 * 55 + 120 * 389
    # Suggestions : seulement ce qu'un ancien devis contient. « Recherche de fuite » et
    # « Débouchage » (présents dans la grille de tarifs seulement) sont écartés, comme
    # « Remplacement chauffe-eau » (seul « remplacement » rappelait l'ancien devis).
    assert [s["libelle"] for s in d["suggestions"]] == ["Évacuation des gravats", "Kit étanchéité SPEC"]
    assert d["suggestions"][1]["raison"] == "Présent dans « Devis Durand.pdf »"


def test_ollama_eteint(client, monkeypatch):
    def refuse(requete):
        raise httpx.ConnectError("refusé")

    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(refuse))
    token = inscrire(client)
    etat = client.get("/devis/generation/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "Ollama" in etat["message"]
    r = generer(client, token)
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_modele_ollama_absent(client, faux_ollama, monkeypatch):
    monkeypatch.setattr(settings, "ollama_modele", "mistral:7b")
    token = inscrire(client)
    etat = client.get("/devis/generation/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "ollama pull mistral:7b" in etat["message"]


def test_claude(client, monkeypatch):
    envoye = {}

    def gerer(requete: httpx.Request) -> httpx.Response:
        corps = json.loads(requete.content)
        envoye.update(corps)
        entree = reponse_modele(corps["messages"][0]["content"])
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": corps["model"],
            "content": [{"type": "tool_use", "id": "t1", "name": "reponse", "input": entree}],
            "stop_reason": "tool_use", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    monkeypatch.setattr(settings, "llm_fournisseur", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-test")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    token = preparer(client)
    d = generer(client, token).json()
    assert d["moteur"] == "claude" and d["total_ht"] == 989.0
    assert envoye["tool_choice"] == {"type": "tool", "name": "reponse"} and envoye["temperature"] == 0
    assert envoye["model"] == settings.claude_modele


def test_claude_cle_refusee(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_fournisseur", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-mauvaise")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    token = inscrire(client)
    r = generer(client, token)
    assert r.status_code == 503 and "refusée" in r.json()["detail"]


def test_claude_sans_cle(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_fournisseur", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    token = inscrire(client)
    assert generer(client, token).status_code == 503


def test_validation_et_connexion(client):
    token = inscrire(client)
    assert generer(client, token, "abc").status_code == 422
    client.cookies.clear()
    assert client.post("/devis/generer", json={"transcription": DICTEE}).status_code == 401


def test_client_et_delai_viennent_de_la_dictee():
    """Cas réel : le modèle avait recopié le client d'un ancien devis (M. Durand → « Madame Durant »)."""
    extraits = [
        {"document_id": "a", "nom": "Devis 2026-018 - M. Durand.pdf", "categorie": "ancien_devis", "contexte": "",
         "contenu": "Client : M. Durand – Toulouse\nDépose baignoire + évacuation des gravats 1 forfait 280,00 €\n"
                    "Paroi vitrée fixe 90 cm (PAR-FIX90) 1 u 320,00 €"},
    ]
    dictee = ("Salle de bain, chez madame Dupont, à Toulouse, déposé de la peignoire, paroi vitrée, début en avril.\n"
              "Avec un mitigeur thermostatique.")
    brut = {
        "titre": "Salle de bain – dépose et paroi", "client": "Madame Durant", "adresse": "Toulouse", "delai": "",
        "taux_tva": 10, "suggestions": [],
        "lignes": [
            {"libelle": "Dépose baignoire + évacuation des gravats", "quantite": 1, "unite": "forfait", "prix_unitaire": 280, "source": 1},
            {"libelle": "Paroi vitrée fixe 90 cm (PAR-FIX90)", "quantite": 1, "unite": "u", "prix_unitaire": 320, "source": 1},
        ],
    }
    d = devis.verifier(brut, extraits, dictee)
    assert d["client"] == "Madame Dupont"
    assert d["adresse"] == "Toulouse"
    assert d["delai"] == ""  # le modèle ne l'a pas repris : rien d'inventé
    assert d["lignes"][-1]["libelle"] == "Mitigeur thermostatique"
    assert d["lignes"][-1]["statut"] == "a_completer"
    assert len(d["lignes"]) == 3 and d["total_ht"] == 600.0

    brut["delai"], brut["client"] = "début en avril", "madame dupont"
    d = devis.verifier(brut, extraits, dictee)
    assert d["delai"] == "Début en avril" and d["client"] == "Madame Dupont"
    brut["delai"] = "début en mai"  # jamais dit
    assert devis.verifier(brut, extraits, dictee)["delai"] == ""


def test_majuscules_du_client():
    assert devis.joli_client("madame dupont") == "Madame Dupont"
    assert devis.joli_client("mme roux") == "Mme Roux"
    assert devis.joli_client("M. Le Gall") == "M. Le Gall"
    assert devis.joli_client("monsieur de la tour") == "Monsieur de La Tour"
    assert devis.client_dicte("Chez M. Martin à Balma, receveur") == "M. Martin"
    assert devis.client_dicte("receveur 120 par 90") == ""
