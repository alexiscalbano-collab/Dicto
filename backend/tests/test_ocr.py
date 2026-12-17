"""Lecture des PDF scannés et des photos (OCR par Tesseract, sur le serveur)."""
import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import extraction
from tests.test_auth import inscrire
from tests.test_documents import envoyer

LIGNES = ("Receveur extra-plat 120x90 : 389,00 EUR HT", "Faience murale 30x60 : 42,00 EUR le m2")

avec_tesseract = pytest.mark.skipif(not extraction.ocr_disponible(), reason="Tesseract n'est pas installé")


def scan(format_: str, angle: int = 0) -> bytes:
    """Une page « scannée » : du texte dessiné dans une image, sans couche texte."""
    image = Image.new("RGB", (1700, 600), "white")
    dessin = ImageDraw.Draw(image)
    police = ImageFont.load_default(size=44)
    for i, ligne in enumerate(LIGNES):
        dessin.text((80, 120 + i * 120), ligne, fill="black", font=police)
    if angle:
        image = image.rotate(angle, expand=True, fillcolor="white")
    buf = io.BytesIO()
    image.save(buf, format=format_, resolution=200)
    return buf.getvalue()


@avec_tesseract
def test_pdf_scanne_lu(client):
    token = inscrire(client)
    doc = envoyer(client, token, "tarifs-scannes.pdf", scan("PDF")).json()
    assert doc["statut"] == "pret", doc
    texte = extraction.extraire_texte(".pdf", scan("PDF"))
    assert "Receveur" in texte and "389,00" in texte and "[Page 1]" in texte


@avec_tesseract
@pytest.mark.parametrize("nom,format_", [("photo.jpg", "JPEG"), ("capture.png", "PNG")])
def test_photo_lue(client, nom, format_):
    token = inscrire(client)
    doc = envoyer(client, token, nom, scan(format_)).json()
    assert doc["statut"] == "pret", doc
    assert "Faience" in extraction.extraire_texte(extraction.extension_de(nom), scan(format_))


def test_image_abimee_signalee(client):
    token = inscrire(client)
    r = envoyer(client, token, "photo.jpg", b"\xff\xd8\xff\xe0 abime")
    assert r.status_code == 201 and r.json()["statut"] in ("erreur", "vide")


def test_sans_tesseract_le_document_est_garde(client, monkeypatch):
    monkeypatch.setattr(extraction, "ocr_disponible", lambda: False)
    token = inscrire(client)
    doc = envoyer(client, token, "photo.png", scan("PNG")).json()
    assert doc["statut"] == "vide" and "pas installée" in doc["message"]


def test_texte_d_un_pdf_normal_garde_sans_ocr(monkeypatch):
    from tests.test_documents import pdf

    def interdit(*a, **k):
        raise AssertionError("pas d'OCR pour une page qui a du texte")

    monkeypatch.setattr(extraction, "_ocr_pages", interdit)
    assert "Receveur" in extraction.extraire_texte(".pdf", pdf())
