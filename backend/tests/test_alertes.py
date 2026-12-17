"""Erreur 500 : réponse sobre, alerte e-mail sans données de l'utilisateur, une seule toutes les 10 minutes."""
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services import alertes
from app.services import email as email_service


@pytest.fixture
def route_qui_plante():
    @app.post("/_test/plante/{devis_id}")
    def plante(devis_id: str):
        raise ValueError("prix secret 1234 € pour M. Martin")

    yield
    app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/_test/plante/{devis_id}"]


@pytest.fixture
def boite(monkeypatch):
    recus = []
    monkeypatch.setattr(email_service, "envoyer", lambda dest, sujet, texte, **_: recus.append((dest, sujet, texte)))
    monkeypatch.setattr(settings, "alerte_email", "moi@exemple.fr")
    alertes._dernieres.clear()
    return recus


def test_alerte_sans_donnees_utilisateur(client, route_qui_plante, boite):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/_test/plante/devis-cache-xyz", json={"client": "M. Martin", "adresse": "12 rue des Lilas"})
    assert r.status_code == 500 and r.json() == {"detail": "Erreur inattendue. Réessayez dans un instant."}
    dest, sujet, texte = boite[0]
    assert dest == "moi@exemple.fr"
    assert "POST /_test/plante/{devis_id}" in sujet
    assert "ValueError" in texte
    for secret in ("Martin", "1234", "Lilas", "devis-cache-xyz"):
        assert secret not in sujet + texte


def test_une_seule_alerte_par_erreur(client, route_qui_plante, boite):
    c = TestClient(app, raise_server_exceptions=False)
    for _ in range(3):
        assert c.post("/_test/plante/1").status_code == 500
    assert len(boite) == 1


def test_pas_d_alerte_sans_adresse(client, route_qui_plante, boite, monkeypatch):
    monkeypatch.setattr(settings, "alerte_email", "")
    c = TestClient(app, raise_server_exceptions=False)
    assert c.post("/_test/plante/1").status_code == 500
    assert boite == []


def test_health_verifie_la_base(client):
    assert client.get("/health").json() == {"status": "ok"}
