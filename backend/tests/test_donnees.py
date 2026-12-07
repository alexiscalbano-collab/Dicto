import pyotp
from sqlalchemy import select

from app.models import Entreprise, SessionAppareil, Utilisateur
from tests.conftest import TestSession
from tests.test_auth import MDP, auth, connecter, inscrire


def test_secret_2fa_chiffre_en_base(client):
    token = inscrire(client)
    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    with TestSession() as db:
        stocke = db.scalar(select(Utilisateur.totp_secret))
    assert stocke and secret not in stocke
    # et la 2FA marche toujours
    r = client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token))
    assert r.json()["totp_actif"] is True


def test_export_ne_contient_pas_les_secrets(client):
    token = inscrire(client)
    client.post("/auth/2fa/activer", headers=auth(token))
    r = client.get("/compte/export", headers=auth(token))
    assert r.status_code == 200
    data = r.json()
    assert data["entreprise"]["nom"] == "Plomberie Martin"
    assert data["utilisateurs"][0]["email"] == "patron@plomberie.fr"
    texte = r.text
    assert "mot_de_passe" not in texte and "argon2" not in texte and "totp_secret" not in texte


def test_export_isole_par_entreprise(client):
    t_a = inscrire(client, "a@a.fr")
    inscrire(client, "b@b.fr")
    emails = [u["email"] for u in client.get("/compte/export", headers=auth(t_a)).json()["utilisateurs"]]
    assert emails == ["a@a.fr"]


def test_suppression_exige_confirmation_et_mdp(client):
    token = inscrire(client)
    assert client.request("DELETE", "/compte", json={"mot_de_passe": MDP, "confirmation": "oui"}, headers=auth(token)).status_code == 400
    assert client.request("DELETE", "/compte", json={"mot_de_passe": "faux", "confirmation": "SUPPRIMER"}, headers=auth(token)).status_code == 400
    assert client.get("/auth/moi", headers=auth(token)).status_code == 200


def test_suppression_efface_tout(client):
    token = inscrire(client)
    connecter(client)  # 2e appareil
    r = client.request("DELETE", "/compte", json={"mot_de_passe": MDP, "confirmation": "SUPPRIMER"}, headers=auth(token))
    assert r.json() == {"supprime": "entreprise"}
    with TestSession() as db:
        assert db.scalar(select(Entreprise)) is None
        assert db.scalar(select(Utilisateur)) is None
        assert db.scalar(select(SessionAppareil)) is None
    # le token ne marche plus et on ne peut plus se connecter
    assert client.get("/auth/moi", headers=auth(token)).status_code == 401
    assert connecter(client).status_code == 401


def test_suppression_ne_touche_pas_les_autres_entreprises(client):
    t_a = inscrire(client, "a@a.fr")
    t_b = inscrire(client, "b@b.fr")
    client.request("DELETE", "/compte", json={"mot_de_passe": MDP, "confirmation": "SUPPRIMER"}, headers=auth(t_a))
    assert client.get("/auth/moi", headers=auth(t_b)).status_code == 200
