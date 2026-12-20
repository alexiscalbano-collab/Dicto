"""Factures : émission depuis un devis prêt, numérotation continue, contenu figé, mentions, paiement, envoi."""
from datetime import date, timedelta

from app.services import factures as routes_factures
from tests.test_auth import auth, inscrire
from tests.test_mes_devis import creer
from tests.test_pdf_envoi import PROFIL, boite, pret, texte_pdf  # noqa: F401 (fixture boite)


def emettre(client, token, devis_id, **donnees):
    return client.post(f"/factures/depuis-devis/{devis_id}", json=donnees, headers=auth(token))


def test_emission_et_contenu(client):
    token = inscrire(client)
    d = pret(client, token)
    r = emettre(client, token, d["id"], client_siren="732 829 320")
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["numero"] == f"F-{date.today().year}-0001"
    assert f["devis_numero"] == d["numero"] and f["statut"] == "emise"
    assert f["total_ttc"] == d["total_ttc"] and f["total_ht"] == d["total_ht"]
    assert f["date_echeance"] == (date.today() + timedelta(days=30)).isoformat()
    assert f["client_siren"] == "732829320"
    assert len(f["lignes"]) == len(d["lignes"])
    # facturer un devis le marque accepté
    assert client.get(f"/devis/{d['id']}", headers=auth(token)).json()["statut"] == "accepte"
    liees = client.get(f"/factures/de-devis/{d['id']}", headers=auth(token)).json()
    assert [x["numero"] for x in liees["factures"]] == [f["numero"]] and liees["facture_possible"] is False


def test_une_seule_facture_par_devis_et_numeros_qui_se_suivent(client):
    token = inscrire(client)
    d1, d2 = pret(client, token), pret(client, token)
    assert emettre(client, token, d1["id"]).json()["numero"].endswith("-0001")
    assert emettre(client, token, d1["id"]).status_code == 409
    assert emettre(client, token, d2["id"]).json()["numero"].endswith("-0002")
    assert [f["numero"][-4:] for f in client.get("/factures", headers=auth(token)).json()] == ["0002", "0001"]


def test_devis_incomplet_refuse(client):
    token = inscrire(client)
    d = creer(client, token)  # profil vide, lignes à revoir
    r = emettre(client, token, d["id"])
    assert r.status_code == 409 and "À compléter" in r.json()["detail"]


def test_date_des_travaux_dans_le_futur_refusee(client):
    token = inscrire(client)
    d = pret(client, token)
    demain = (date.today() + timedelta(days=1)).isoformat()
    assert emettre(client, token, d["id"], date_execution=demain).status_code == 400


def test_la_facture_est_figee(client):
    """Modifier le devis ou l'entreprise après coup ne change pas la facture émise."""
    token = inscrire(client)
    d = pret(client, token)
    f = emettre(client, token, d["id"]).json()
    client.put("/entreprise", json={**PROFIL, "nom": "Nouveau Nom SARL"}, headers=auth(token))
    client.put(f"/devis/{d['id']}", json={"titre": "Autre", "client": "Autre client", "lignes": [], "statut": "accepte"}, headers=auth(token))
    apres = client.get(f"/factures/{f['id']}", headers=auth(token)).json()
    assert apres == f
    contenu = client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content
    assert "Plomberie Martin" in texte_pdf(contenu) and "Nouveau Nom" not in texte_pdf(contenu)
    # et pas de route pour la modifier ou la supprimer
    assert client.put(f"/factures/{f['id']}", json={}, headers=auth(token)).status_code == 405
    assert client.delete(f"/factures/{f['id']}", headers=auth(token)).status_code == 405


def test_un_devis_facture_ne_se_supprime_pas(client):
    token = inscrire(client)
    d = pret(client, token)
    emettre(client, token, d["id"])
    r = client.delete(f"/devis/{d['id']}", headers=auth(token))
    assert r.status_code == 409 and "facturé" in r.json()["detail"]


def test_pdf_mentions_obligatoires(client):
    token = inscrire(client)
    d = pret(client, token)
    f = emettre(client, token, d["id"], client_siren="73282932000074").json()
    r = client.get(f"/factures/{f['id']}/pdf", headers=auth(token))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    t = " ".join(texte_pdf(r.content).split())
    for attendu in (
        "FACTURE", f["numero"], d["numero"], "SIRET 73282932000074", "RM 732 829 320 Toulouse", "73282932000074",
        "prestation de services", "Date d'échéance", "Pas d'escompte", "40 €", "MAAF Pro", "Total TTC",
    ):
        assert attendu in t, attendu


def test_franchise_tva(client):
    token = inscrire(client)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    d = pret(client, token)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    f = emettre(client, token, d["id"]).json()
    assert f["franchise_tva"] is True and f["total_tva"] == 0 and f["total_ttc"] == f["total_ht"]
    t = " ".join(texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content).split())
    assert "293 B" in t


def test_paiement(client):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    r = client.post(f"/factures/{f['id']}/paiement", json={"payee": True}, headers=auth(token)).json()
    assert r["statut"] == "payee" and r["date_paiement"] == date.today().isoformat()
    assert "Payée le" in texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content)
    demain = (date.today() + timedelta(days=1)).isoformat()
    assert client.post(f"/factures/{f['id']}/paiement", json={"payee": True, "date_paiement": demain}, headers=auth(token)).status_code == 400
    r = client.post(f"/factures/{f['id']}/paiement", json={"payee": False}, headers=auth(token)).json()
    assert r["statut"] == "emise" and r["date_paiement"] is None


def test_en_retard(client):
    from app.models import Facture
    from tests.conftest import TestSession

    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    with TestSession() as db:
        db.get(Facture, __import__("uuid").UUID(f["id"])).date_echeance = date.today() - timedelta(days=1)
        db.commit()
    assert client.get(f"/factures/{f['id']}", headers=auth(token)).json()["statut"] == "en_retard"


def test_envoi(client, boite):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    r = client.post(f"/factures/{f['id']}/envoyer", json={"email": "client@exemple.fr"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["envoye_a"] == "client@exemple.fr"
    (dest, sujet, corps), options = boite[0]
    assert dest == "client@exemple.fr" and f["numero"] in sujet and "avant le" in corps
    nom, contenu, type_mime = options["pieces_jointes"][0]
    assert nom == f"Facture-{f['numero']}.pdf" and contenu.startswith(b"%PDF")


def test_isolation_entre_entreprises(client):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    autre = inscrire(client, email="autre@exemple.fr")
    assert client.get(f"/factures/{f['id']}", headers=auth(autre)).status_code == 404
    assert client.get(f"/factures/{f['id']}/pdf", headers=auth(autre)).status_code == 404
    assert client.get("/factures", headers=auth(autre)).json() == []


def test_export_rgpd_contient_les_factures(client):
    token = inscrire(client)
    f = emettre(client, token, pret(client, token)["id"]).json()
    export = client.get("/compte/export", headers=auth(token)).json()
    assert [x["numero"] for x in export["factures"]] == [f["numero"]]


