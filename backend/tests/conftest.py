import os
import tempfile

# Base SQLite en mémoire pour les tests (pas besoin de PostgreSQL)
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["DOSSIER_DOCUMENTS"] = tempfile.mkdtemp(prefix="dicto-docs-")
os.environ["EMBEDDINGS_FOURNISSEUR"] = "mots_cles"  # pas de téléchargement de modèle en test
os.environ["DATA_ENCRYPTION_KEY"] = "ZmDfcTF7_60GrrY167zsiPd67pEvs0aGOv2oasOM1Pg="
os.environ["JWT_SECRET"] = "secret-de-test-0123456789abcdef0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import security
from app.db import Base, get_db
from app.main import app

engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _get_db_test():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security.limiteur._echecs.clear()
    app.dependency_overrides[get_db] = _get_db_test
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
