"""Relances automatiques : factures impayées (3 fois, tous les 7 jours) et devis sans réponse (1 fois)."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import BASE_TEST, TestSession, engine
from tests.test_auth import auth, inscrire
from tests.test_pdf_envoi import PROFIL, boite  # noqa: F401  (fixture)
from tests.test_tva import L
from tests.test_tva import devis as _devis
from app.services import relances


def devis(client, token, lignes):
    """Le devis de test réenregistre le profil : on remet les relances après."""
    d = _devis(client, token, lignes)
    activer(client, token, ACTIF.get(token, False))
    return d


ACTIF: dict[str, bool] = {}

MAINTENANT = datetime.now(timezone.utc)


def activer(client, token, actif=True):
    ACTIF[token] = actif
    r = client.put("/entreprise", json={**PROFIL, "relances_auto": actif}, headers=auth(token))
    assert r.status_code == 200 and r.json()["relances_auto"] is actif


def passage(jours: float):
    with TestSession() as db:
        return relances.faire_les_relances(db, MAINTENANT + timedelta(days=jours))


def facture_envoyee(client, token):
    d = devis(client, token, [L("Pose", 1000)])
    f = client.post(f"/factures/depuis-devis/{d['id']}", json={}, headers=auth(token)).json()
    assert client.post(f"/factures/{f['id']}/envoyer", json={"email": "client@exemple.fr", "copie": False},
                       headers=auth(token)).status_code == 200
    return f


def test_facture_relancee_trois_fois_puis_plus(client, boite):
    token = inscrire(client)
    f = facture_envoyee(client, token)
    boite.clear()
    # Pas activé : rien
    assert passage(31)["factures"] == 0
    activer(client, token)
    assert passage(29)["factures"] == 0  # pas encore échue (30 jours)
    assert passage(31)["factures"] == 1
    (dest, sujet, texte), options = boite[-1]
    assert dest == "client@exemple.fr" and sujet.startswith("Rappel") and "1 100,00 € TTC" in texte
    assert options["pieces_jointes"][0][0] == f"Facture-{f['numero']}.pdf"
    assert options["repondre_a"] == PROFIL["email_contact"]
    assert passage(32)["factures"] == 0  # moins de 7 jours après
    assert passage(38)["factures"] == 1
    assert passage(45)["factures"] == 1
    assert boite[-1][0][1].startswith("Dernier rappel") and "pénalités" in boite[-1][0][2]
    assert passage(60)["factures"] == 0
    g = client.get(f"/factures/{f['id']}", headers=auth(token)).json()
    assert g["relances"] == 3 and g["relance_le"]


def test_facture_payee_ou_annulee_pas_relancee(client, boite):
    token = inscrire(client)
    activer(client, token)
    f = facture_envoyee(client, token)
    client.post(f"/factures/{f['id']}/paiement", json={"payee": True}, headers=auth(token))
    assert passage(31)["factures"] == 0
    client.post(f"/factures/{f['id']}/paiement", json={"payee": False}, headers=auth(token))
    client.post(f"/factures/{f['id']}/avoir", json={"motif": "Erreur"}, headers=auth(token))
    assert passage(31)["factures"] == 0
    assert client.post(f"/factures/{f['id']}/relancer", headers=auth(token)).status_code == 409


def test_relance_manuelle_et_echec_d_envoi(client, boite, monkeypatch):
    token = inscrire(client)
    f = facture_envoyee(client, token)
    r = client.post(f"/factures/{f['id']}/relancer", headers=auth(token))
    assert r.status_code == 200 and r.json()["relances"] == 1

    from app.services import email

    def panne(*a, **k):
        raise email.EnvoiImpossible("Serveur d'e-mails indisponible.")

    monkeypatch.setattr(email, "envoyer", panne)
    assert client.post(f"/factures/{f['id']}/relancer", headers=auth(token)).status_code == 502
    assert client.get(f"/factures/{f['id']}", headers=auth(token)).json()["relances"] == 1  # réservation annulée


def test_devis_sans_reponse_relance_une_fois(client, boite):
    token = inscrire(client)
    activer(client, token)
    d = devis(client, token, [L("Pose", 1000)])
    client.post(f"/devis/{d['id']}/envoyer", json={"email": "c@exemple.fr", "copie": False}, headers=auth(token))
    premier = boite[-1][0][2].split("#jeton=", 1)[1].split()[0]
    assert passage(6)["devis"] == 0
    assert passage(8)["devis"] == 1
    (dest, sujet, texte), _ = boite[-1]
    assert dest == "c@exemple.fr" and "/accepter#jeton=" in texte
    nouveau = texte.split("#jeton=", 1)[1].split()[0]
    assert client.post("/public/devis", json={"jeton": premier}).status_code == 404
    vu = client.post("/public/devis", json={"jeton": nouveau}).json()
    assert vu["valable_jusqu_au"][:10] == (MAINTENANT + timedelta(days=30)).date().isoformat()  # pas prolongé
    assert passage(20)["devis"] == 0
    assert client.get(f"/devis/{d['id']}", headers=auth(token)).json()["relance_le"]


def test_devis_accepte_refuse_ou_perime_pas_relance(client, boite):
    token = inscrire(client)
    activer(client, token)
    for _ in range(2):
        d = devis(client, token, [L("Pose", 1000)])
        client.post(f"/devis/{d['id']}/envoyer", json={"email": "c@exemple.fr", "copie": False}, headers=auth(token))
    jeton = boite[-1][0][2].split("#jeton=", 1)[1].split()[0]
    client.post("/public/devis/refuser", json={"jeton": jeton})
    autre = boite[0][0][2].split("#jeton=", 1)[1].split()[0]
    client.post("/public/devis/accepter", json={"jeton": autre, "nom": "Jean", "accepte": True})
    assert passage(8)["devis"] == 0

    d = devis(client, token, [L("Pose", 1000)])
    client.post(f"/devis/{d['id']}/envoyer", json={"email": "c@exemple.fr", "copie": False}, headers=auth(token))
    assert passage(29.5)["devis"] == 0  # expire dans moins d'un jour


def test_deux_processus_n_envoient_jamais_la_meme_relance(client, boite):
    """Deux workers lisent la même facture en même temps : la réservation en base n'en laisse passer qu'un."""
    token = inscrire(client)
    f = facture_envoyee(client, token)
    activer(client, token)
    boite.clear()
    from app.models import Facture
    with TestSession() as a, TestSession() as b:
        fa, fb = a.get(Facture, uuid.UUID(f["id"])), b.get(Facture, uuid.UUID(f["id"]))
        moment = MAINTENANT + timedelta(days=31)
        assert relances.relancer_facture(a, fa, moment) is True
        assert relances.relancer_facture(b, fb, moment) is False  # déjà prise par l'autre
    assert len(boite) == 1


@pytest.mark.skipif(not BASE_TEST.startswith("postgresql"), reason="verrou PostgreSQL")
def test_verrou_postgresql_un_seul_passage_a_la_fois(client, boite):
    from sqlalchemy import text
    with engine.connect() as autre_processus:
        assert autre_processus.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": relances.VERROU_RELANCES})
        with TestSession() as db:
            assert relances.passage_unique(db) is None  # un autre processus fait déjà le passage
        autre_processus.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": relances.VERROU_RELANCES})
        autre_processus.commit()
    with TestSession() as db:
        assert relances.passage_unique(db) == {"factures": 0, "devis": 0, "echecs": 0}
