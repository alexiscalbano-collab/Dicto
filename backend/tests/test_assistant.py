"""Assistant : réponses tirées des documents, sources citées, montants vérifiés par le code."""
import json

import httpx
import pytest

from app.config import settings
from app.services import llm
from tests.test_auth import auth, inscrire
from tests.test_documents import envoyer, pdf
from tests.test_rag import CATALOGUE, tarifs_txt


def numero(message: str, texte: str) -> int | None:
    import re
    for n, bloc in re.findall(r"\[(\d+)\] ([^\[]*)", message):
        if texte in bloc:
            return int(n)
    return None


@pytest.fixture
def modele(monkeypatch):
    """Faux Ollama : la réponse est fabriquée par une fonction que chaque test choisit."""
    etat = {"repondre": None, "appels": 0}

    def gerer(requete: httpx.Request) -> httpx.Response:
        corps = json.loads(requete.content)
        etat["appels"] += 1
        etat["dernier"] = corps
        contenu = json.dumps(etat["repondre"](corps["messages"][1]["content"]))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": contenu}})

    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    return etat


def preparer(client) -> str:
    token = inscrire(client)
    envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE))
    envoyer(client, token, "tarifs.txt", tarifs_txt())
    return token


def demander(client, token, question):
    return client.post("/assistant", json={"question": question}, headers=auth(token))


def test_reponse_avec_source_et_montant_verifie(client, modele):
    modele["repondre"] = lambda m: {"trouve": True, "reponse": "Le receveur REC-120 est à 389,00 € HT.", "sources": [numero(m, "REC-120")]}
    token = preparer(client)
    r = demander(client, token, "Quel est mon prix pour le receveur 120x90 ?")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["trouve"] and d["verifie"] and d["moteur"] == "ollama"
    assert d["sources"][0]["nom"] == "catalogue.pdf" and "REC-120" in d["sources"][0]["extrait"]
    envoi = modele["dernier"]
    assert envoi["format"]["required"] == ["trouve", "reponse", "sources"]
    assert "REC-120" in envoi["messages"][1]["content"]


def test_montant_invente_signale(client, modele):
    modele["repondre"] = lambda m: {"trouve": True, "reponse": "Le receveur REC-120 est à 349 € HT.", "sources": [numero(m, "REC-120")]}
    token = preparer(client)
    d = demander(client, token, "Prix du receveur 120x90 ?").json()
    assert d["trouve"] and d["verifie"] is False


def test_sans_source_valide_non_verifie(client, modele):
    modele["repondre"] = lambda m: {"trouve": True, "reponse": "C'est 389,00 €.", "sources": [99, "x", True]}
    token = preparer(client)
    d = demander(client, token, "Prix du receveur 120x90 ?").json()
    assert d["verifie"] is False and len(d["sources"]) == 1  # on montre quand même le passage le plus proche


def test_rien_trouve(client, modele):
    modele["repondre"] = lambda m: {"trouve": False, "reponse": "", "sources": []}
    token = preparer(client)
    d = demander(client, token, "Quel temps fera-t-il demain à Toulouse ?").json()
    assert d["trouve"] is False and d["sources"] == [] and "Documents" in d["reponse"]


def test_sans_document_le_modele_n_est_pas_appele(client, modele):
    token = inscrire(client)
    d = demander(client, token, "Prix du receveur ?").json()
    assert d["trouve"] is False and modele["appels"] == 0


def test_moteur_eteint_et_validation(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("non"))))
    token = preparer(client)
    r = demander(client, token, "Prix du receveur 120x90 ?")
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]
    assert demander(client, token, "a").status_code == 422
    assert demander(client, token, "x" * 501).status_code == 422
    client.cookies.clear()
    assert client.post("/assistant", json={"question": "Prix ?"}).status_code == 401


def test_documents_d_une_autre_entreprise_invisibles(client, modele):
    modele["repondre"] = lambda m: {"trouve": False, "reponse": "", "sources": []}
    preparer(client)
    client.cookies.clear()
    autre = inscrire(client, email="autre@exemple.fr")
    d = demander(client, autre, "Prix du receveur 120x90 ?").json()
    assert d["trouve"] is False and modele["appels"] == 0  # aucun passage : rien d'une autre entreprise


def test_reponse_sans_numeros_de_sources():
    """Cas réel : qwen recopiait « [1] CGV – … » à la fin de sa réponse."""
    from app.routers.assistant import sans_citations

    assert sans_citations("Paiement à 30 jours [1].\n\n[1] CGV - Plomberie Martin.docx · Paiement") == "Paiement à 30 jours."
    assert sans_citations("Le receveur coûte 389 € (extrait 2) et la pose 320 € [1, 3].") == "Le receveur coûte 389 € et la pose 320 €."
    assert sans_citations("Sources : [2] tarifs.xlsx") == ""
    assert sans_citations("Acompte de 30 % à la signature.") == "Acompte de 30 % à la signature."
