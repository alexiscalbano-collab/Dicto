"""Équipe : invitation d'un employé, acceptation, droits, retrait."""
import pytest

from app.services import email as email_service
from tests.test_auth import MDP, auth, connecter, inscrire
from tests.test_mes_devis import creer

MDP_EMPLOYE = "MotDePasseEmploye2026"


@pytest.fixture
def invitations(monkeypatch):
    recus = []
    monkeypatch.setattr(email_service, "envoyer_invitation", lambda dest, ent, par, lien: recus.append((dest, ent, par, lien)))
    return recus


def jeton(lien: str) -> str:
    assert "/invitation#jeton=" in lien
    return lien.split("#jeton=")[1]


def inviter(client, token, email="paul@plomberie.fr"):
    return client.post("/equipe/invitations", json={"email": email}, headers=auth(token))


def accepter(client, j, mdp=MDP_EMPLOYE):
    return client.post("/auth/invitation", json={"jeton": j, "mot_de_passe": mdp, "accepte_conditions": True})


def test_inviter_puis_accepter(client, invitations):
    patron = inscrire(client)
    r = inviter(client, patron, "Paul@Plomberie.fr")
    assert r.status_code == 201 and r.json()["invitations"][0]["email"] == "paul@plomberie.fr"
    dest, entreprise, par, lien = invitations[-1]
    assert dest == "paul@plomberie.fr" and entreprise == "Plomberie Martin" and par == "patron@plomberie.fr"

    client.cookies.clear()
    infos = client.post("/auth/invitation/infos", json={"jeton": jeton(lien)}).json()
    assert infos == {"email": "paul@plomberie.fr", "entreprise": "Plomberie Martin"}
    r = accepter(client, jeton(lien))
    assert r.status_code == 201 and r.json()["etape"] == "complet"
    employe = r.json()["access_token"]
    moi = client.get("/auth/moi", headers=auth(employe)).json()
    assert moi["role"] == "employe" and moi["entreprise"] == "Plomberie Martin"

    # même entreprise : il voit les devis et peut en créer
    creer(client, patron)
    assert len(client.get("/devis", headers=auth(employe)).json()) == 1
    creer(client, employe)
    assert len(client.get("/devis", headers=auth(patron)).json()) == 2
    # mais ne gère ni l'équipe ni « Mon entreprise »
    assert client.get("/equipe", headers=auth(employe)).status_code == 403
    assert inviter(client, employe, "autre@x.fr").status_code == 403
    assert client.put("/entreprise", json={"nom": "Pirate"}, headers=auth(employe)).status_code == 403

    membres = client.get("/equipe", headers=auth(patron)).json()
    assert [m["role"] for m in membres["membres"]] == ["patron", "employe"] and membres["invitations"] == []


def test_lien_a_usage_unique_et_conditions_obligatoires(client, invitations):
    patron = inscrire(client)
    inviter(client, patron)
    j = jeton(invitations[-1][3])
    client.cookies.clear()
    r = client.post("/auth/invitation", json={"jeton": j, "mot_de_passe": MDP_EMPLOYE})
    assert r.status_code == 400 and "conditions" in r.json()["detail"]
    assert accepter(client, j).status_code == 201
    client.cookies.clear()
    assert accepter(client, j).status_code == 400


def test_nouvelle_invitation_remplace_l_ancienne(client, invitations):
    patron = inscrire(client)
    inviter(client, patron)
    ancien = jeton(invitations[-1][3])
    inviter(client, patron)
    assert len(client.get("/equipe", headers=auth(patron)).json()["invitations"]) == 1
    client.cookies.clear()
    assert accepter(client, ancien).status_code == 400
    assert accepter(client, jeton(invitations[-1][3])).status_code == 201


def test_invitation_annulee(client, invitations):
    patron = inscrire(client)
    inv = inviter(client, patron).json()["invitations"][0]
    assert client.delete(f"/equipe/invitations/{inv['id']}", headers=auth(patron)).json()["invitations"] == []
    client.cookies.clear()
    assert accepter(client, jeton(invitations[-1][3])).status_code == 400


def test_adresse_deja_inscrite_refusee(client, invitations):
    patron = inscrire(client)
    inscrire(client, email="deja@exemple.fr")
    assert inviter(client, patron, "deja@exemple.fr").status_code == 409
    assert inviter(client, patron, "pas-une-adresse").status_code == 422


def test_faux_jeton(client):
    for faux in ("", "abc", "00000000-0000-0000-0000-000000000000.x"):
        assert client.post("/auth/invitation/infos", json={"jeton": faux}).status_code == 400


def test_retirer_un_employe(client, invitations):
    patron = inscrire(client)
    inviter(client, patron)
    client.cookies.clear()
    employe = accepter(client, jeton(invitations[-1][3])).json()["access_token"]
    d = creer(client, employe)
    membres = client.get("/equipe", headers=auth(patron)).json()["membres"]
    id_employe = next(m["id"] for m in membres if m["role"] == "employe")
    id_patron = next(m["id"] for m in membres if m["role"] == "patron")

    assert client.delete(f"/equipe/membres/{id_patron}", headers=auth(patron)).status_code == 400
    r = client.delete(f"/equipe/membres/{id_employe}", headers=auth(patron))
    assert [m["role"] for m in r.json()["membres"]] == ["patron"]
    # plus d'accès pour lui, mais son devis reste à l'entreprise
    assert client.get("/auth/moi", headers=auth(employe)).status_code == 401
    client.cookies.clear()
    assert connecter(client, "paul@plomberie.fr", MDP_EMPLOYE).status_code == 401
    assert client.get(f"/devis/{d['id']}", headers=auth(patron)).status_code == 200


def test_isolation_entre_entreprises(client, invitations):
    patron = inscrire(client)
    autre = inscrire(client, email="autre@exemple.fr")
    inv = inviter(client, patron).json()["invitations"][0]
    membres = client.get("/equipe", headers=auth(patron)).json()["membres"]
    assert client.delete(f"/equipe/invitations/{inv['id']}", headers=auth(autre)).status_code == 404
    assert client.delete(f"/equipe/membres/{membres[0]['id']}", headers=auth(autre)).status_code == 404


def test_un_employe_ne_peut_pas_supprimer_l_entreprise(client, invitations):
    patron = inscrire(client)
    inviter(client, patron)
    client.cookies.clear()
    employe = accepter(client, jeton(invitations[-1][3])).json()["access_token"]
    r = client.request("DELETE", "/compte", json={"confirmation": "SUPPRIMER", "mot_de_passe": MDP_EMPLOYE}, headers=auth(employe))
    assert r.status_code == 200
    # seul son compte a disparu
    assert client.get("/auth/moi", headers=auth(patron)).json()["entreprise"] == "Plomberie Martin"
    assert MDP
