import os
import tempfile

# Base SQLite en mémoire pour les tests (pas besoin de PostgreSQL).
# Pour vérifier avec PostgreSQL, comme en production : TEST_DATABASE_URL=postgresql+psycopg://... pytest
BASE_TEST = os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ["DATABASE_URL"] = BASE_TEST
os.environ["DOSSIER_DOCUMENTS"] = tempfile.mkdtemp(prefix="dicto-docs-")
os.environ["EMBEDDINGS_FOURNISSEUR"] = "mots_cles"  # pas de téléchargement de modèle en test
os.environ["DATA_ENCRYPTION_KEY"] = "ZmDfcTF7_60GrrY167zsiPd67pEvs0aGOv2oasOM1Pg="
os.environ["JWT_SECRET"] = "secret-de-test-0123456789abcdef0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from alembic import command

from app import security
from app.db import Base, get_db
from app.main import app
from app.migrations import _config

engine = (
    create_engine(BASE_TEST, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    if BASE_TEST.startswith("sqlite")
    else create_engine(BASE_TEST)
)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _get_db_test():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


CODES_EMAIL: list[tuple[str, str, str]] = []  # (destinataire, code, but) : codes envoyés pendant le test


@pytest.fixture
def client(monkeypatch):
    from app.services import email as email_service

    # Les codes partent dans CODES_EMAIL, pas dans les e-mails comptés par les tests (un test peut le remplacer)
    CODES_EMAIL.clear()
    monkeypatch.setattr(email_service, "envoyer_code", lambda dest, code, but: CODES_EMAIL.append((dest, code, but)))
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:  # table d'Alembic : hors des modèles, à vider aussi
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    Base.metadata.create_all(engine)
    with engine.begin() as conn:  # schéma créé depuis les modèles : déjà à la dernière version
        command.stamp(_config(conn), "head")
    security.limiteur._echecs.clear()
    security.limiteur_inscriptions._echecs.clear()
    security.limiteur_avis_compte._echecs.clear()
    security.limiteur_renvoi._echecs.clear()
    app.dependency_overrides[get_db] = _get_db_test
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
