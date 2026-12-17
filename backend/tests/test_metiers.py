"""Dicto pour tous les métiers : bâtiment, comptabilité, juridique, autre."""
import pytest

from app.metiers import METIERS, PROFILS, profil
from tests.test_auth import MDP, auth
from tests.test_generation import faux_ollama, generer  # noqa: F401 (fixture faux_ollama)
from tests.test_mes_devis import brouillon
from tests.test_pdf_envoi import PROFIL, texte_pdf

PROFIL_COMPTABLE = {
    **{k: v for k, v in PROFIL.items() if not k.startswith(("assurance", "mediateur"))},
    "nom": "Cabinet Durand",
    "forme_juridique": "SAS",
    "immatriculation": "RCS Toulouse 732 829 320",
    "metier": "comptabilite",
    "clients_particuliers": False,
}
LIGNES_COMPTABLES = [
    {"libelle": "Tenue comptable mensuelle", "quantite": 12, "unite": "mois", "prix_unitaire": 180, "statut": "valide"},
    {"libelle": "Bilan et liasse fiscale", "quantite": 1, "unite": "forfait", "prix_unitaire": 950, "statut": "valide"},
]


def inscrire_metier(client, metier, email="cabinet@exemple.fr"):
    r = client.post("/auth/inscription", json={
        "entreprise": "Cabinet Durand", "email": email, "mot_de_passe": MDP, "accepte_conditions": True, "metier": metier,
    })
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def devis_comptable(client, token, **profil_en_plus):
    assert client.put("/entreprise", json={**PROFIL_COMPTABLE, **profil_en_plus}, headers=auth(token)).status_code == 200
    donnees = brouillon(titre="Mission comptable annuelle", client="SARL Dupont", adresse="Toulouse",
                        taux_tva=20, lignes=LIGNES_COMPTABLES, dictee="")
    r = client.post("/devis", json=donnees, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()


def pdf_devis(client, token, d) -> str:
    r = client.get(f"/devis/{d['id']}/pdf", headers=auth(token))
    assert r.status_code == 200, r.text
    return " ".join(texte_pdf(r.content).split())


def test_chaque_metier_a_un_profil_complet():
    assert set(METIERS) == set(PROFILS)
    for p in PROFILS.values():
        assert p.libelle and p.qui and p.exemple and p.vocabulaire and p.dictee_exemple
    assert profil(None) == profil("batiment") == profil("inconnu")


@pytest.mark.parametrize("metier", METIERS)
def test_inscription_avec_le_metier(client, metier):
    token = inscrire_metier(client, metier)
    assert client.get("/entreprise", headers=auth(token)).json()["metier"] == metier


def test_metier_inconnu_refuse(client):
    r = client.post("/auth/inscription", json={
        "entreprise": "X Co", "email": "x@exemple.fr", "mot_de_passe": MDP, "accepte_conditions": True, "metier": "pirate",
    })
    assert r.status_code == 422


def test_comptable_pour_entreprises_sans_assurance_ni_mediateur(client):
    token = inscrire_metier(client, "comptabilite")
    d = devis_comptable(client, token)
    assert d["a_completer_avant_envoi"] == []
    t = pdf_devis(client, token, d)
    assert "Adresse du client" in t and "Bon pour accord" in t
    for absent in ("décennale", "déchets", "chantier", "travaux", "médiateur", "rétractation", "Devis reçu avant"):
        assert absent not in t, absent


def test_comptable_avec_des_particuliers_doit_avoir_un_mediateur(client):
    token = inscrire_metier(client, "comptabilite")
    d = devis_comptable(client, token, clients_particuliers=True)
    assert "Mon entreprise : médiateur de la consommation" in d["a_completer_avant_envoi"]
    client.put("/entreprise", json={**PROFIL_COMPTABLE, "clients_particuliers": True, "mediateur_nom": "CNPM"}, headers=auth(token))
    d = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    assert d["a_completer_avant_envoi"] == []
    t = pdf_devis(client, token, d)
    assert "CNPM" in t and "rétractation" in t


def test_assurance_professionnelle_imprimee_si_renseignee(client):
    token = inscrire_metier(client, "juridique")
    d = devis_comptable(client, token, metier="juridique", assurance_nom="MMA Pro", assurance_contrat="RCP-42")
    t = pdf_devis(client, token, d)
    assert "Assurance de responsabilité civile professionnelle souscrite auprès de MMA Pro" in t
    assert "RCP-42" in t and "couvrant les travaux" not in t


def test_le_batiment_garde_ses_mentions(client):
    from tests.test_pdf_envoi import pret

    token = inscrire_metier(client, "batiment")
    d = pret(client, token)
    t = pdf_devis(client, token, d)
    for present in ("décennale", "Gestion des déchets", "Adresse du chantier", "Devis reçu avant l'exécution des travaux",
                    "couvrant les travaux réalisés en France métropolitaine"):
        assert present in t, present
    # sans assureur, le devis du bâtiment n'est pas prêt
    client.put("/entreprise", json={**PROFIL, "assurance_nom": ""}, headers=auth(token))
    d = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    assert "Mon entreprise : assureur décennale" in d["a_completer_avant_envoi"]


def test_facture_d_un_comptable(client):
    token = inscrire_metier(client, "comptabilite")
    d = devis_comptable(client, token)
    f = client.post(f"/factures/depuis-devis/{d['id']}", json={}, headers=auth(token)).json()
    t = " ".join(texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content).split())
    assert "Prestation réalisée le" in t and "Adresse du client" in t
    assert "décennale" not in t and "Travaux réalisés" not in t


def test_l_ia_recoit_les_consignes_du_metier(client, faux_ollama):
    token = inscrire_metier(client, "comptabilite")
    generer(client, token, "Pour la SARL Dupont : tenue comptable sur 12 mois et le bilan.")
    systeme = faux_ollama["requetes"][-1]["messages"][0]["content"]
    assert "cabinet d'expertise comptable" in systeme and "Tenue comptable mensuelle" in systeme
    assert "artisan du bâtiment" not in systeme and "Receveur" not in systeme


def test_la_dictee_recoit_le_vocabulaire_du_metier(client, monkeypatch):
    from app.services import transcription

    recu = {}
    monkeypatch.setattr(transcription, "transcrire", lambda audio, ext, vocabulaire="": recu.update(v=vocabulaire) or "texte")
    token = inscrire_metier(client, "juridique")
    r = client.post("/devis/transcrire", files={"audio": ("d", b"\x1aE\xdf\xa3", "audio/webm")}, headers=auth(token))
    assert r.status_code == 200 and "convention d'honoraires" in recu["v"]


def test_entrepreneur_individuel_porte_la_mention_ei(client):
    from tests.test_pdf_envoi import pret

    token = inscrire_metier(client, "batiment")
    d = pret(client, token)  # PROFIL : forme « EI »
    t = pdf_devis(client, token, d)
    assert "Plomberie Martin EI" in t
    f = client.post(f"/factures/depuis-devis/{d['id']}", json={}, headers=auth(token)).json()
    tf = " ".join(texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content).split())
    assert "Plomberie Martin EI" in tf and "Adresse du client et du chantier" in tf


def test_pas_de_double_mention_ei():
    from app.services.pdf_devis import denomination

    assert denomination("Jean Dupont EI", "EI") == "Jean Dupont EI"
    assert denomination("EI Jean Dupont", "EI (micro-entreprise)") == "EI Jean Dupont"
    assert denomination("Jean Dupont", "EI (micro-entreprise)") == "Jean Dupont EI"
    assert denomination("Cabinet Durand", "SAS") == "Cabinet Durand"


def test_formulaire_de_retractation_avec_des_particuliers(client):
    from tests.test_pdf_envoi import pret

    token = inscrire_metier(client, "batiment")
    t = pdf_devis(client, token, pret(client, token))
    assert "Formulaire de rétractation" in t and "aucun paiement ne peut lui être demandé avant 7 jours" in t
    # et pas pour un cabinet qui ne travaille qu'avec des entreprises
    token2 = inscrire_metier(client, "comptabilite", email="pro@exemple.fr")
    assert "Formulaire de rétractation" not in pdf_devis(client, token2, devis_comptable(client, token2))
