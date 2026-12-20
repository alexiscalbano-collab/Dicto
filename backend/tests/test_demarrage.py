"""Démarrage guidé : trois étapes, documents d'exemple en un clic."""
import pytest

from app.services import exemples
from tests.test_auth import auth, inscrire
from tests.test_pdf_envoi import PROFIL
from tests.test_tva import L, devis


def etapes(d):
    return {e["cle"]: e["fait"] for e in d["etapes"]}


def test_parcours_complet(client):
    token = inscrire(client)
    d = client.get("/demarrage", headers=auth(token)).json()
    assert etapes(d) == {"entreprise": False, "documents": False, "devis": False}
    assert d["visible"] and not d["termine"] and d["manquants"]

    d = client.post("/demarrage/exemples", headers=auth(token)).json()
    assert etapes(d)["documents"] and d["exemples_charges"] == 4
    docs = client.get("/documents", headers=auth(token)).json()
    assert len(docs) == 4 and all(x["nom"].startswith(exemples.PREFIXE) for x in docs)
    assert {x["statut"] for x in docs} == {"pret"}
    assert client.post("/demarrage/exemples", headers=auth(token)).status_code == 409

    devis(client, token, [L("Pose", 100)])  # remplit aussi « Mon entreprise »
    d = client.get("/demarrage", headers=auth(token)).json()
    assert d["termine"] and not d["visible"]


def test_les_prix_d_exemple_sont_trouves(client):
    token = inscrire(client)
    client.post("/demarrage/exemples", headers=auth(token))
    r = client.get("/documents/recherche", params={"q": "receveur extra-plat"}, headers=auth(token)).json()
    assert any("389,00" in x["contenu"] for x in r)


@pytest.mark.parametrize("metier,mot", [("comptabilite", "Liasse fiscale"), ("juridique", "statuts de SAS"), ("autre", "Demi-journée")])
def test_exemples_selon_le_metier(client, metier, mot):
    token = inscrire(client)
    client.put("/entreprise", json={**PROFIL, "metier": metier}, headers=auth(token))
    client.post("/demarrage/exemples", headers=auth(token))
    docs = client.get("/documents", headers=auth(token)).json()
    textes = " ".join(client.get(f"/documents/{x['id']}", headers=auth(token)).json()["apercu"] for x in docs)
    assert mot in textes


def test_retirer_les_exemples_et_masquer(client):
    token = inscrire(client)
    client.post("/demarrage/exemples", headers=auth(token))
    d = client.request("DELETE", "/demarrage/exemples", headers=auth(token)).json()
    assert d["exemples_charges"] == 0 and not etapes(d)["documents"]
    assert client.get("/documents", headers=auth(token)).json() == []
    d = client.post("/demarrage/masquer", headers=auth(token)).json()
    assert not d["visible"] and not d["termine"]
