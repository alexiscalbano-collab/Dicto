import pytest
from sqlalchemy import create_engine, inspect, select, text

from app import security
from app.models import CodeEmail
from app.services import email as email_service
from tests.conftest import TestSession
from tests.test_auth import MDP, auth, connecter, inscrire


def derniere_version() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.migrations import INI

    return ScriptDirectory.from_config(Config(str(INI))).get_current_head()


@pytest.fixture
def boite(monkeypatch):
    """Intercepte les e-mails envoyés : boite[-1] = (destinataire, code, but)."""
    recus = []
    monkeypatch.setattr(email_service, "envoyer_code", lambda dest, code, but: recus.append((dest, code, but)))
    return recus


def activer_email(client, token, boite, email="perso@gmail.com"):
    r = client.post("/auth/2fa/email/activer", json={"email": email}, headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["email_masque"] == "p***@gmail.com"
    dest, code, but = boite[-1]
    assert (dest, but) == (email, "activation")
    r = client.post("/auth/2fa/email/confirmer", json={"code": code}, headers=auth(token))
    assert r.json() == {"totp_actif": True, "methode": "email"}


def test_activation_par_email(client, boite):
    token = inscrire(client)
    client.post("/auth/2fa/email/activer", json={"email": "perso@gmail.com"}, headers=auth(token))
    assert client.post("/auth/2fa/email/confirmer", json={"code": "000000"}, headers=auth(token)).status_code in (400,)
    code = boite[-1][1]
    client.post("/auth/2fa/email/confirmer", json={"code": code}, headers=auth(token))
    moi = client.get("/auth/moi", headers=auth(token)).json()
    assert moi["totp_actif"] is True and moi["methode_2fa"] == "email" and moi["email_2fa"] == "p***@gmail.com"


def test_connexion_avec_code_email(client, boite):
    token = inscrire(client)
    activer_email(client, token, boite)
    client.cookies.clear()

    r = connecter(client).json()
    assert r["etape"] == "2fa" and r["methode"] == "email" and r["email_masque"] == "p***@gmail.com"
    dest, code, but = boite[-1]
    assert (dest, but) == ("perso@gmail.com", "connexion")

    assert client.post("/auth/verification", json={"token_temporaire": r["token_temporaire"], "code": "111111"}).status_code == 401
    ok = client.post("/auth/verification", json={"token_temporaire": r["token_temporaire"], "code": code})
    assert ok.json()["etape"] == "complet"
    # un code ne sert qu'une fois
    assert client.post("/auth/verification", json={"token_temporaire": r["token_temporaire"], "code": code}).status_code == 401


def test_renvoi_limite_a_30_secondes(client, boite):
    token = inscrire(client)
    activer_email(client, token, boite)
    temp = connecter(client).json()["token_temporaire"]
    r = client.post("/auth/verification/renvoyer", json={"token_temporaire": temp})
    assert r.status_code == 429


def test_renvoi_invalide_l_ancien_code(client, boite, monkeypatch):
    monkeypatch.setattr(security, "CODE_EMAIL_DELAI_RENVOI_S", 0)
    token = inscrire(client)
    activer_email(client, token, boite)
    temp = connecter(client).json()["token_temporaire"]
    ancien = boite[-1][1]
    client.post("/auth/verification/renvoyer", json={"token_temporaire": temp})
    nouveau = boite[-1][1]
    if ancien != nouveau:
        assert client.post("/auth/verification", json={"token_temporaire": temp, "code": ancien}).status_code == 401
    assert client.post("/auth/verification", json={"token_temporaire": temp, "code": nouveau}).json()["etape"] == "complet"


def test_code_bloque_apres_5_erreurs(client, boite):
    token = inscrire(client)
    client.post("/auth/2fa/email/activer", json={"email": "perso@gmail.com"}, headers=auth(token))
    bon = boite[-1][1]
    faux = "000000" if bon != "000000" else "111111"
    for _ in range(5):
        client.post("/auth/2fa/email/confirmer", json={"code": faux}, headers=auth(token))
    assert client.post("/auth/2fa/email/confirmer", json={"code": bon}, headers=auth(token)).status_code == 400


def test_code_stocke_en_empreinte(client, boite):
    token = inscrire(client)
    client.post("/auth/2fa/email/activer", json={"email": "perso@gmail.com"}, headers=auth(token))
    code = boite[-1][1]
    with TestSession() as db:
        empreinte = db.scalar(select(CodeEmail.empreinte))
    assert code not in empreinte and len(empreinte) == 64


def test_desactiver_2fa_email(client, boite, monkeypatch):
    monkeypatch.setattr(security, "CODE_EMAIL_DELAI_RENVOI_S", 0)
    token = inscrire(client)
    activer_email(client, token, boite)
    client.post("/auth/2fa/code-email", headers=auth(token))
    dest, code, but = boite[-1]
    assert but == "action"
    assert client.post("/auth/2fa/desactiver", json={"mot_de_passe": "faux", "code": code}, headers=auth(token)).status_code == 400
    client.post("/auth/2fa/code-email", headers=auth(token))
    code = boite[-1][1]
    r = client.post("/auth/2fa/desactiver", json={"mot_de_passe": MDP, "code": code}, headers=auth(token))
    assert r.json() == {"totp_actif": False}
    assert connecter(client).json()["etape"] == "complet"


def test_migration_ajoute_les_colonnes(tmp_path):
    from app.migrations import ajouter_colonnes_manquantes

    engine = create_engine(f"sqlite:///{tmp_path}/ancienne.db")
    with engine.begin() as conn:  # table telle qu'elle existait avant
        conn.execute(text("CREATE TABLE utilisateurs (id CHAR(32) PRIMARY KEY, totp_actif BOOLEAN)"))
    ajouter_colonnes_manquantes(engine)
    colonnes = {c["name"] for c in inspect(engine).get_columns("utilisateurs")}
    assert {"methode_2fa", "email_2fa", "totp_secret"} <= colonnes


def test_alembic_cree_le_schema_des_modeles(tmp_path):
    """Les migrations donnent exactement le schéma des modèles : rien n'est oublié."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.db import Base
    from app.migrations import mettre_a_jour_schema

    engine = create_engine(f"sqlite:///{tmp_path}/neuve.db")
    mettre_a_jour_schema(engine)
    assert "alembic_version" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []


def test_base_d_avant_alembic_est_reprise(tmp_path):
    from app.migrations import mettre_a_jour_schema

    engine = create_engine(f"sqlite:///{tmp_path}/ancienne.db")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE utilisateurs (id CHAR(32) PRIMARY KEY, totp_actif BOOLEAN)"))
    mettre_a_jour_schema(engine)
    colonnes = {c["name"] for c in inspect(engine).get_columns("utilisateurs")}
    assert {"methode_2fa", "email_2fa", "totp_secret"} <= colonnes
    with engine.connect() as conn:
        # rattachée à 0001, puis mise à jour par les migrations suivantes
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == derniere_version()
    assert "identites_externes" in inspect(engine).get_table_names()
    mettre_a_jour_schema(engine)  # un deuxième démarrage ne casse rien
