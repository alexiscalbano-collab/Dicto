import io
from pathlib import Path

import docx
from openpyxl import Workbook
from reportlab.pdfgen import canvas

from app.config import settings
from tests.test_auth import MDP, auth, inscrire


# ---------- Fichiers de test ----------

def pdf(lignes=("Receveur extra-plat 120x90 : 389,00 EUR HT", "Faience murale 30x60 : 42,00 EUR / m2")) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i, ligne in enumerate(lignes):
        c.drawString(72, 750 - 20 * i, ligne)
    c.save()
    return buf.getvalue()


def pdf_vide() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.rect(100, 100, 200, 200)  # un dessin, pas de texte (comme un scan)
    c.save()
    return buf.getvalue()


def xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Catalogue"
    ws.append(["Référence", "Désignation", "Prix HT"])
    ws.append(["REC-120", "Receveur extra-plat 120x90", 389])
    ws.append(["FAI-3060", "Faïence murale 30x60 (m²)", 42])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def docx_() -> bytes:
    d = docx.Document()
    d.add_paragraph("Conditions générales de vente – Plomberie Martin")
    d.add_paragraph("Acompte de 30 % à la signature du devis. Validité du devis : 3 mois.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def envoyer(client, token, nom, contenu, categorie="tarifs"):
    return client.post(
        "/documents", files={"fichier": (nom, contenu)}, data={"categorie": categorie}, headers=auth(token)
    )


# ---------- Envoi et extraction ----------

def test_envoi_pdf_extrait_le_texte(client):
    token = inscrire(client)
    r = envoyer(client, token, "catalogue.pdf", pdf())
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["statut"] == "pret" and doc["extension"] == ".pdf" and doc["categorie"] == "tarifs"
    detail = client.get(f"/documents/{doc['id']}", headers=auth(token)).json()
    assert "Receveur extra-plat 120x90" in detail["apercu"]


def test_envoi_excel(client):
    token = inscrire(client)
    doc = envoyer(client, token, "tarifs.xlsx", xlsx()).json()
    apercu = client.get(f"/documents/{doc['id']}", headers=auth(token)).json()["apercu"]
    assert "[Feuille : Catalogue]" in apercu
    assert "REC-120 | Receveur extra-plat 120x90 | 389" in apercu
    assert "Faïence" in apercu


def test_envoi_word_et_csv_et_txt(client):
    token = inscrire(client)
    d1 = envoyer(client, token, "cgv.docx", docx_(), "legal").json()
    assert d1["statut"] == "pret"
    csv_ = "Désignation;Prix\nPose faïence m²;55\n".encode("cp1252")  # export Excel français
    d2 = envoyer(client, token, "pose.csv", csv_).json()
    assert "Pose faïence m² | 55" in client.get(f"/documents/{d2['id']}", headers=auth(token)).json()["apercu"]
    d3 = envoyer(client, token, "notes.txt", "Taux horaire plomberie : 52 euros HT".encode()).json()
    assert d3["statut"] == "pret"


def test_pdf_sans_texte_signale(client):
    token = inscrire(client)
    doc = envoyer(client, token, "scan.pdf", pdf_vide()).json()
    assert doc["statut"] == "vide" and "scan" in doc["message"]


def test_pdf_abime_signale_sans_planter(client):
    token = inscrire(client)
    r = envoyer(client, token, "abime.pdf", b"%PDF-1.4\n n'importe quoi")
    assert r.status_code == 201
    assert r.json()["statut"] in ("erreur", "vide")


# ---------- Contrôles de sécurité ----------

def test_format_refuse(client):
    token = inscrire(client)
    assert envoyer(client, token, "virus.exe", b"MZ\x90\x00").status_code == 415
    assert envoyer(client, token, "photo.gif", b"GIF89a").status_code == 415
    assert envoyer(client, token, "photo.jpg", b"<html>").status_code == 415
    assert envoyer(client, token, "photo.png", b"\xff\xd8\xff").status_code == 415


def test_faux_pdf_refuse(client):
    token = inscrire(client)
    r = envoyer(client, token, "facture.pdf", b"<html>pas un pdf</html>")
    assert r.status_code == 415 and "vrai PDF" in r.json()["detail"]


def test_fichier_trop_lourd(client, monkeypatch):
    monkeypatch.setattr(settings, "taille_max_document_mo", 1)
    token = inscrire(client)
    gros = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 10)
    assert envoyer(client, token, "gros.pdf", gros).status_code == 413


def test_doublon_refuse(client):
    token = inscrire(client)
    contenu = pdf()
    assert envoyer(client, token, "a.pdf", contenu).status_code == 201
    r = envoyer(client, token, "copie.pdf", contenu)
    assert r.status_code == 409 and "a.pdf" in r.json()["detail"]


def test_categorie_invalide(client):
    token = inscrire(client)
    assert envoyer(client, token, "a.pdf", pdf(), categorie="n'importe").status_code == 422


def test_nom_de_fichier_jamais_utilise_comme_chemin(client):
    token = inscrire(client)
    doc = envoyer(client, token, "../../../etc/passwd.txt", b"contenu de test assez long pour etre garde").json()
    fichiers = list(Path(settings.dossier_documents).rglob("*"))
    assert all("passwd" not in f.name for f in fichiers)
    assert any(f.name == f"{doc['id']}.txt" for f in fichiers)


def test_sans_connexion(client):
    assert client.post("/documents", files={"fichier": ("a.pdf", pdf())}, data={"categorie": "tarifs"}).status_code == 401
    assert client.get("/documents").status_code == 401


# ---------- Isolation entre entreprises ----------

def test_isolation_entre_entreprises(client):
    t_a = inscrire(client, "a@a.fr")
    t_b = inscrire(client, "b@b.fr")
    doc = envoyer(client, t_a, "secret.pdf", pdf()).json()

    assert client.get("/documents", headers=auth(t_b)).json() == []
    assert client.get(f"/documents/{doc['id']}", headers=auth(t_b)).status_code == 404
    assert client.get(f"/documents/{doc['id']}/fichier", headers=auth(t_b)).status_code == 404
    assert client.delete(f"/documents/{doc['id']}", headers=auth(t_b)).status_code == 404
    # le même fichier peut être envoyé par une autre entreprise (pas un doublon pour elle)
    assert envoyer(client, t_b, "secret.pdf", pdf()).status_code == 201


# ---------- Liste, téléchargement, suppression ----------

def test_liste_telechargement_suppression(client):
    token = inscrire(client)
    contenu = pdf()
    doc = envoyer(client, token, "catalogue fournisseur.pdf", contenu).json()
    envoyer(client, token, "tarifs.xlsx", xlsx())

    liste = client.get("/documents", headers=auth(token)).json()
    assert [d["nom"] for d in liste] == ["tarifs.xlsx", "catalogue fournisseur.pdf"]  # plus récent d'abord

    r = client.get(f"/documents/{doc['id']}/fichier", headers=auth(token))
    assert r.status_code == 200 and r.content == contenu
    assert "catalogue" in r.headers["content-disposition"]

    assert client.delete(f"/documents/{doc['id']}", headers=auth(token)).json() == {"supprime": True}
    assert client.get(f"/documents/{doc['id']}", headers=auth(token)).status_code == 404
    assert not list(Path(settings.dossier_documents).rglob(f"{doc['id']}*"))


# ---------- RGPD ----------

def test_export_liste_les_documents(client):
    token = inscrire(client)
    envoyer(client, token, "catalogue.pdf", pdf())
    docs = client.get("/compte/export", headers=auth(token)).json()["documents"]
    assert docs[0]["nom"] == "catalogue.pdf" and docs[0]["categorie"] == "tarifs"
    assert "texte" not in docs[0]


def test_suppression_du_compte_efface_les_fichiers(client):
    token = inscrire(client)
    doc = envoyer(client, token, "catalogue.pdf", pdf()).json()
    assert list(Path(settings.dossier_documents).rglob(f"{doc['id']}*"))
    client.request("DELETE", "/compte", json={"mot_de_passe": MDP, "confirmation": "SUPPRIMER"}, headers=auth(token))
    assert not list(Path(settings.dossier_documents).rglob(f"{doc['id']}*"))


# ---------- Changement de catégorie ----------

def test_changer_la_categorie(client):
    token = inscrire(client)
    doc = envoyer(client, token, "devis-durand.pdf", pdf()).json()
    r = client.patch(f"/documents/{doc['id']}", json={"categorie": "ancien_devis"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["categorie"] == "ancien_devis"
    assert client.get("/documents", headers=auth(token)).json()[0]["categorie"] == "ancien_devis"
    assert client.patch(f"/documents/{doc['id']}", json={"categorie": "n'importe"}, headers=auth(token)).status_code == 422


def test_changer_la_categorie_d_une_autre_entreprise(client):
    t_a = inscrire(client, "a@a.fr")
    t_b = inscrire(client, "b@b.fr")
    doc = envoyer(client, t_a, "a.pdf", pdf()).json()
    assert client.patch(f"/documents/{doc['id']}", json={"categorie": "legal"}, headers=auth(t_b)).status_code == 404


# ---------- Robustesse ----------

def test_erreur_inattendue_de_lecture_ne_fait_pas_planter(client, monkeypatch):
    from app.services import extraction

    def plante(*_):
        raise ImportError("librairie absente")

    monkeypatch.setattr(extraction, "extraire_texte", plante)
    token = inscrire(client)
    r = envoyer(client, token, "cgv.docx", docx_(), "legal")
    assert r.status_code == 201
    assert r.json()["statut"] == "erreur" and "Lecture impossible" in r.json()["message"]
