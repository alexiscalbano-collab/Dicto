"""Mot de passe oublié : lien par e-mail, 30 minutes, usage unique."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from app.models import CodeEmail
from app.services import email as email_service
from tests.conftest import TestSession
from tests.test_auth import MDP, auth, connecter, inscrire

NOUVEAU = "UnNouveauMotDePasse2026"


@pytest.fixture
def liens(monkeypatch):
    recus = []
    monkeypatch.setattr(email_service, "envoyer_lien_reinitialisation", lambda dest, lien: recus.append((dest, lien)))
    return recus


def jeton(lien: str) -> str:
    assert "/reinitialisation#jeton=" in lien
    return lien.split("#jeton=")[1]


def test_reinitialisation_complete(client, liens):
    token = inscrire(client)
    assert client.post("/auth/mot-de-passe-oublie", json={"email": "Patron@Plomberie.fr"}).json() == {"ok": True}
    dest, lien = liens[-1]
    assert dest == "patron@plomberie.fr"

    r = client.post("/auth/reinitialiser", json={"jeton": jeton(lien), "mot_de_passe": NOUVEAU})
    assert r.status_code == 200
    # l'ancien mot de passe ne marche plus, le nouveau oui
    assert connecter(client).status_code == 401
    assert connecter(client, mdp=NOUVEAU).json()["etape"] == "complet"
    # les sessions ouvertes avant sont fermées
    assert client.get("/auth/moi", headers=auth(token)).status_code == 401


def test_lien_a_usage_unique(client, liens):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    j = jeton(liens[-1][1])
    assert client.post("/auth/reinitialiser", json={"jeton": j, "mot_de_passe": NOUVEAU}).status_code == 200
    assert client.post("/auth/reinitialiser", json={"jeton": j, "mot_de_passe": "EncoreUnAutre2026"}).status_code == 400


def test_lien_expire(client, liens):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    with TestSession() as db:
        db.execute(update(CodeEmail).values(expire_le=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
    r = client.post("/auth/reinitialiser", json={"jeton": jeton(liens[-1][1]), "mot_de_passe": NOUVEAU})
    assert r.status_code == 400
    assert connecter(client).json()["etape"] == "complet"


@pytest.mark.parametrize("faux", ["n-importe-quoi", "00000000-0000-0000-0000-000000000000.abc", ""])
def test_lien_invalide(client, liens, faux):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    assert client.post("/auth/reinitialiser", json={"jeton": faux, "mot_de_passe": NOUVEAU}).status_code == 400


def test_secret_modifie_refuse(client, liens):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    id_lien, secret = jeton(liens[-1][1]).split(".", 1)
    r = client.post("/auth/reinitialiser", json={"jeton": f"{id_lien}.{secret[:-1]}x", "mot_de_passe": NOUVEAU})
    assert r.status_code == 400


def test_e_mail_inconnu_meme_reponse(client, liens):
    r = client.post("/auth/mot-de-passe-oublie", json={"email": "personne@exemple.fr"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert liens == []


def test_nouvelle_demande_annule_l_ancien_lien(client, liens):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    ancien = jeton(liens[-1][1])
    with TestSession() as db:  # passe le délai de 30 s entre deux demandes
        db.execute(update(CodeEmail).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    assert len(liens) == 2
    assert client.post("/auth/reinitialiser", json={"jeton": ancien, "mot_de_passe": NOUVEAU}).status_code == 400
    assert client.post("/auth/reinitialiser", json={"jeton": jeton(liens[-1][1]), "mot_de_passe": NOUVEAU}).status_code == 200


def test_demandes_limitees(client, liens):
    inscrire(client)
    for _ in range(5):
        client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    assert client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"}).status_code == 429
    assert len(liens) == 1  # une seule toutes les 30 s
    # la connexion n'est pas bloquée pour autant
    assert connecter(client).json()["etape"] == "complet"


def test_mot_de_passe_trop_court(client, liens):
    inscrire(client)
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    r = client.post("/auth/reinitialiser", json={"jeton": jeton(liens[-1][1]), "mot_de_passe": "court"})
    assert r.status_code == 422
    assert connecter(client, mdp=MDP).json()["etape"] == "complet"


def test_la_double_authentification_reste_demandee(client, liens, monkeypatch):
    codes = []
    monkeypatch.setattr(email_service, "envoyer_code", lambda dest, code, but: codes.append(code))
    token = inscrire(client)
    client.post("/auth/2fa/email/activer", json={"email": "perso@gmail.com"}, headers=auth(token))
    client.post("/auth/2fa/email/confirmer", json={"code": codes[-1]}, headers=auth(token))
    client.cookies.clear()
    client.post("/auth/mot-de-passe-oublie", json={"email": "patron@plomberie.fr"})
    client.post("/auth/reinitialiser", json={"jeton": jeton(liens[-1][1]), "mot_de_passe": NOUVEAU})
    assert connecter(client, mdp=NOUVEAU).json()["etape"] == "2fa"
