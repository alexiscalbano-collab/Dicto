"""Factures archivées à l'émission : le PDF téléchargé, envoyé et conservé est celui de l'émission, figé."""
import hashlib

from app.models import Facture
from tests.conftest import TestSession
from tests.test_auth import auth, inscrire
from tests.test_factures import emettre
from tests.test_pdf_envoi import PROFIL, pret
from tests.test_tva import L, devis, texte_pdf


def telecharger(client, token, f):
    return client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content


def test_le_pdf_ne_change_plus_apres_l_emission(client):
    token = inscrire(client)
    d = pret(client, token)
    f = emettre(client, token, d["id"]).json()
    assert f["electronique"] is True
    original = telecharger(client, token, f)
    with TestSession() as db:
        archive = db.get(Facture, __import__("uuid").UUID(f["id"]))
        assert archive.pdf_chemin and archive.facturx is True
        assert archive.pdf_empreinte == hashlib.sha256(original).hexdigest()
    # L'entreprise change de nom (ou de logo) : la facture émise, elle, ne bouge pas
    client.put("/entreprise", json={**PROFIL, "nom": "Nouveau Nom SARL"}, headers=auth(token))
    assert telecharger(client, token, f) == original
    assert "Nouveau Nom" not in texte_pdf(telecharger(client, token, f))


def test_version_acquittee_au_paiement(client):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    original = telecharger(client, token, f)
    client.post(f"/factures/{f['id']}/paiement", json={"payee": True}, headers=auth(token))
    acquittee = telecharger(client, token, f)
    assert acquittee != original and "Payée le" in " ".join(texte_pdf(acquittee).split())
    assert telecharger(client, token, f) == acquittee  # figée elle aussi
    client.post(f"/factures/{f['id']}/paiement", json={"payee": False}, headers=auth(token))
    assert telecharger(client, token, f) == original


def test_facture_d_avant_l_archivage_archivee_au_premier_telechargement(client):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    with TestSession() as db:
        archive = db.get(Facture, __import__("uuid").UUID(f["id"]))
        archive.pdf_chemin = archive.pdf_empreinte = archive.facturx = None
        db.commit()
    premier = telecharger(client, token, f)
    assert premier.startswith(b"%PDF") and telecharger(client, token, f) == premier


def test_autoliquidation_exige_le_siren_du_client(client):
    token = inscrire(client)
    client.put("/entreprise", json=PROFIL, headers=auth(token))
    d = devis(client, token, [L("Pose de cloisons (sous-traitance)", 1000, 0)])
    mention = "Autoliquidation : TVA due par le preneur, art. 283-2 nonies du CGI"
    d = client.put(f"/devis/{d['id']}", json={**d, "mention_exoneration": mention, "client_email": "rh@entreprise.fr",
                                              "statut": "brouillon"}, headers=auth(token)).json()
    r = emettre(client, token, d["id"], client_siren="")
    assert r.status_code == 409 and "SIREN du client" in r.json()["detail"]
    r = emettre(client, token, d["id"], client_siren="732 829 320")
    assert r.status_code == 201 and r.json()["electronique"] is True
    from tests.test_facturx import lire, xml_du_pdf
    x = xml_du_pdf(client, token, r.json()["id"])  # Schematron EN 16931 compris (BR-AE-xx)
    assert set(lire(x, "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:CategoryCode")) == {"AE"}


def test_caracteres_hors_police(client):
    """Émojis et symboles absents de la police : retirés ou remplacés, jamais une case vide (interdite en PDF/A)."""
    token = inscrire(client)
    client.put("/entreprise", json=PROFIL, headers=auth(token))
    d = devis(client, token, [L("Robinet 🚿 posé ✓", 120)])
    texte = " ".join(texte_pdf(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content).split())
    assert "Robinet posé oui" in texte and "🚿" not in texte
