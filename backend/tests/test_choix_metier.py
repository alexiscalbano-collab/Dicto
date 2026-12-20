"""Écran « Quel est votre métier ? » : à la première connexion du responsable, puis dans Mon entreprise."""
from app.services import devis as service
from tests.test_auth import auth, inscrire
from tests.test_equipe import accepter, invitations, inviter, jeton  # noqa: F401 (fixture invitations)
from tests.test_metiers import inscrire_metier
from tests.test_pdf_envoi import PROFIL


def moi(client, token):
    return client.get("/auth/moi", headers=auth(token)).json()


def test_premiere_connexion_choix_puis_parametres(client):
    token = inscrire(client)
    m = moi(client, token)
    assert m["metier_a_choisir"] and m["metier"] == "batiment"  # textes par défaut en attendant

    r = client.put("/entreprise/metier", json={"metier": "juridique", "precision": "ignorée"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["metier"] == "juridique" and r.json()["metier_precision"] == ""
    m = moi(client, token)
    assert not m["metier_a_choisir"] and m["metier"] == "juridique"

    r = client.put("/entreprise/metier", json={"metier": "autre", "precision": "  Paysagiste   et élagage "}, headers=auth(token))
    assert r.json()["metier_precision"] == "Paysagiste et élagage"
    # Dans Mon entreprise, le métier et la précision se retrouvent et se modifient
    r = client.put("/entreprise", json={**PROFIL, "metier": "autre", "metier_precision": "Photographe"}, headers=auth(token))
    assert r.json()["metier"] == "autre" and r.json()["metier_precision"] == "Photographe"
    assert client.put("/entreprise/metier", json={"metier": "notaire"}, headers=auth(token)).status_code == 422


def test_deja_choisi_a_l_inscription(client):
    assert not moi(client, inscrire_metier(client, "comptabilite"))["metier_a_choisir"]


def test_un_employe_n_a_rien_a_choisir(client, invitations):
    patron = inscrire(client)
    inviter(client, patron)
    client.cookies.clear()
    employe = accepter(client, jeton(invitations[-1][3])).json()["access_token"]
    assert not moi(client, employe)["metier_a_choisir"]
    assert client.put("/entreprise/metier", json={"metier": "autre"}, headers=auth(employe)).status_code == 403


def test_la_precision_guide_l_ia():
    assert "un professionnel indépendant (paysagiste)" in service.systeme("autre", "paysagiste")
    assert "notaire" in service.systeme("juridique")
