"""Espace d'administration : réservé aux adresses ADMIN_EMAILS avec la double authentification."""
import pyotp
import pytest

from app.config import settings
from app.models import Entreprise, JournalAdmin
from tests.conftest import TestSession
from tests.test_auth import auth, inscrire

ADMIN = "admin@exemple.fr"


@pytest.fixture
def admin_token(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", f" {ADMIN.upper()} , autre@exemple.fr")
    token = inscrire(client, email=ADMIN)
    return token


def activer_2fa(client, token) -> str:
    """Active la 2FA par appli ; la session en cours reste valable."""
    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    assert client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token)).status_code == 200
    return token


def test_inconnu_pour_les_autres(client, admin_token):
    autre = inscrire(client, email="client@exemple.fr")
    assert client.get("/admin/statistiques", headers=auth(autre)).status_code == 404
    assert client.get("/auth/moi", headers=auth(autre)).json()["admin"] is False


def test_double_authentification_exigee(client, admin_token):
    assert client.get("/auth/moi", headers=auth(admin_token)).json()["admin"] is True
    r = client.get("/admin/statistiques", headers=auth(admin_token))
    assert r.status_code == 403 and "double authentification" in r.json()["detail"]


def test_gestion_d_une_entreprise(client, admin_token):
    token = activer_2fa(client, admin_token)
    cl = inscrire(client, email="client@exemple.fr")

    stats = client.get("/admin/statistiques", headers=auth(token)).json()
    assert stats["entreprises"] == 2 and stats["revenu_mensuel_estime"] == 0

    liste = client.get("/admin/entreprises", params={"q": "client@"}, headers=auth(token)).json()
    assert len(liste) == 1 and liste[0]["utilisateurs"] == 1
    eid = liste[0]["id"]

    d = client.put(f"/admin/entreprises/{eid}/formule", json={"formule": "pro"}, headers=auth(token)).json()
    assert d["formule"] == "pro" and not d["formule_offerte"]
    assert client.get("/admin/statistiques", headers=auth(token)).json()["revenu_mensuel_estime"] == 25
    assert client.get("/auth/moi", headers=auth(cl)).json()["formule"] == "pro"

    d = client.post(f"/admin/entreprises/{eid}/suspendre", json={"motif": "Impayé"}, headers=auth(token)).json()
    assert d["suspendue"] is True
    r = client.get("/auth/moi", headers=auth(cl))
    assert r.status_code == 403 and "suspendu" in r.json()["detail"]
    client.post(f"/admin/entreprises/{eid}/reactiver", headers=auth(token))
    assert client.get("/auth/moi", headers=auth(cl)).status_code == 200

    uid = d["utilisateurs_liste"][0]["id"]
    client.post(f"/admin/utilisateurs/{uid}/deconnecter", headers=auth(token))
    assert client.get("/auth/moi", headers=auth(cl)).status_code == 401

    actions = [l["action"] for l in client.get("/admin/journal", headers=auth(token)).json()]
    assert actions[:4] == ["deconnexion", "reactivation", "suspension", "formule"]


def test_pas_de_contenu_client(client, admin_token):
    """L'administrateur voit des nombres, jamais le contenu des devis ni des documents."""
    token = activer_2fa(client, admin_token)
    inscrire(client, email="client@exemple.fr")
    eid = client.get("/admin/entreprises", params={"q": "client@"}, headers=auth(token)).json()[0]["id"]
    d = client.get(f"/admin/entreprises/{eid}", headers=auth(token)).json()
    assert set(d) >= {"devis", "factures", "documents"} and all(isinstance(d[k], int) for k in ("devis", "factures", "documents"))
    chemins = [p for p in client.get("/openapi.json").json()["paths"] if p.startswith("/admin")]
    assert chemins and not any(m in p for p in chemins for m in ("devis", "document", "facture", "dictee"))


def test_ne_se_bloque_pas_lui_meme(client, admin_token):
    token = activer_2fa(client, admin_token)
    moi = client.get("/auth/moi", headers=auth(token)).json()
    eid = client.get("/admin/entreprises", params={"q": ADMIN}, headers=auth(token)).json()[0]["id"]
    assert client.post(f"/admin/entreprises/{eid}/suspendre", json={"motif": "test"}, headers=auth(token)).status_code == 409
    assert client.post(f"/admin/utilisateurs/{moi['id']}/retirer-2fa", json={"motif": "test"}, headers=auth(token)).status_code == 409


def test_acces_offert_a_vie_au_demarrage(client, admin_token):
    from app.services.administration import offrir_aux_admins

    with TestSession() as db:
        offrir_aux_admins(db)
        offrir_aux_admins(db)  # deux démarrages : une seule trace
        e = db.query(Entreprise).one()
        assert e.formule == "entreprise" and e.formule_offerte is True
        assert db.query(JournalAdmin).count() == 1
    moi = client.get("/auth/moi", headers=auth(admin_token)).json()
    assert moi["formule"] == "entreprise" and moi["formule_offerte"] is True


def test_formule_entreprise_utilisateurs_illimites(client, admin_token):
    from app.formules import FORMULES

    assert FORMULES["entreprise"].utilisateurs is None
    token = activer_2fa(client, admin_token)
    inscrire(client, email="client@exemple.fr")
    eid = client.get("/admin/entreprises", params={"q": "client@"}, headers=auth(token)).json()[0]["id"]
    d = client.put(f"/admin/entreprises/{eid}/formule", json={"formule": "entreprise"}, headers=auth(token)).json()
    assert d["formule"] == "entreprise"
    assert client.get("/admin/statistiques", headers=auth(token)).json()["revenu_mensuel_estime"] == 89
