"""Contrôle des fichiers envoyés et extraction de leur texte.

Formats acceptés : PDF, Excel (.xlsx), Word (.docx), CSV, texte, photos (JPEG, PNG).

Les PDF scannés et les photos sont lus par OCR (Tesseract, en français, sur le serveur : rien ne part
chez un tiers). Sans Tesseract installé, ils sont gardés mais sans texte.
"""
import csv
import io
import re
import shutil
import subprocess
import time
import zipfile

from app.config import settings

FORMATS = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
IMAGES = (".jpg", ".jpeg", ".png")
OCR_PAGES_MAX = 30  # pages scannées lues par document
OCR_DUREE_MAX = 240  # secondes pour tout le document
OCR_PIXELS_MAX = 40_000_000  # refuse les images piégées (« bombes de décompression »)
TEXTE_PAGE_MIN = 25  # en dessous, la page est considérée comme scannée
TEXTE_MAX = 2_000_000  # caractères gardés par document
DECOMPRESSE_MAX = 100 * 1024 * 1024  # protection contre les "zip bombs" (xlsx et docx sont des zip)
LIGNES_EXCEL_MAX = 50_000


class FichierRefuse(Exception):
    """Fichier refusé avant traitement (type, taille, contenu)."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


class ErreurExtraction(Exception):
    """Fichier accepté mais illisible (PDF protégé, fichier abîmé...)."""


def extension_de(nom: str) -> str:
    i = nom.rfind(".")
    return nom[i:].lower() if i != -1 else ""


def verifier(nom: str, contenu: bytes) -> str:
    """Vérifie le fichier et renvoie son extension. Lève FichierRefuse sinon."""
    ext = extension_de(nom)
    if ext not in FORMATS:
        raise FichierRefuse("Format non accepté. Formats possibles : PDF, Excel (.xlsx), Word (.docx), CSV, TXT, JPEG, PNG.", 415)
    if len(contenu) == 0:
        raise FichierRefuse("Le fichier est vide.")
    if len(contenu) > settings.taille_max_document_mo * 1024 * 1024:
        raise FichierRefuse(f"Fichier trop lourd : {settings.taille_max_document_mo} Mo maximum.", 413)

    # Le contenu doit correspondre à l'extension (on ne se fie pas au nom du fichier)
    if ext == ".pdf" and not contenu.startswith(b"%PDF-"):
        raise FichierRefuse("Ce fichier n'est pas un vrai PDF.", 415)
    if ext in (".xlsx", ".docx"):
        if not contenu.startswith(b"PK\x03\x04"):
            raise FichierRefuse("Ce fichier n'est pas un vrai fichier Office.", 415)
        try:
            with zipfile.ZipFile(io.BytesIO(contenu)) as z:
                if sum(i.file_size for i in z.infolist()) > DECOMPRESSE_MAX:
                    raise FichierRefuse("Fichier trop volumineux une fois décompressé.", 413)
        except zipfile.BadZipFile:
            raise FichierRefuse("Fichier Office abîmé.", 415)
    if ext in (".jpg", ".jpeg") and not contenu.startswith(b"\xff\xd8\xff"):
        raise FichierRefuse("Ce fichier n'est pas une vraie image JPEG.", 415)
    if ext == ".png" and not contenu.startswith(b"\x89PNG\r\n\x1a\n"):
        raise FichierRefuse("Ce fichier n'est pas une vraie image PNG.", 415)
    if ext in (".csv", ".txt") and b"\x00" in contenu[:8192]:
        raise FichierRefuse("Ce fichier n'est pas un fichier texte.", 415)
    return ext


def _decoder(contenu: bytes) -> str:
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            return contenu.decode(encodage)
        except UnicodeDecodeError:
            continue
    return contenu.decode("utf-8", errors="replace")


# ---------- OCR ----------

def ocr_disponible() -> bool:
    return shutil.which("tesseract") is not None


def _ocr_image(image, fin: float) -> str:
    """Texte d'une image PIL, par Tesseract (français + anglais pour les références)."""
    reste = fin - time.monotonic()
    if reste <= 1:
        return ""
    image = image.convert("L")  # niveaux de gris : plus rapide, aussi précis
    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    try:
        sortie = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "fra+eng", "--psm", "3"],
            input=tampon.getvalue(), capture_output=True, timeout=reste, check=True,
        )
    except subprocess.TimeoutExpired:
        return ""
    except (subprocess.CalledProcessError, OSError):
        raise ErreurExtraction("Lecture du scan impossible.")
    return sortie.stdout.decode("utf-8", errors="replace").strip()


def _image(contenu: bytes) -> str:
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not ocr_disponible():
        return ""
    Image.MAX_IMAGE_PIXELS = OCR_PIXELS_MAX
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(contenu)))  # photo prise de travers au téléphone
        image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
        raise ErreurExtraction("Image abîmée, illisible ou trop grande.")
    return _ocr_image(image, time.monotonic() + OCR_DUREE_MAX)


def _ocr_pages(contenu: bytes, numeros: list[int]) -> dict[int, str]:
    """OCR des pages (numérotées à partir de 1) d'un PDF, rendues à 200 dpi."""
    import pypdfium2 as pdfium

    fin = time.monotonic() + OCR_DUREE_MAX
    textes = {}
    try:
        pdf = pdfium.PdfDocument(contenu)
    except pdfium.PdfiumError:
        raise ErreurExtraction("PDF abîmé ou illisible.")
    try:
        for n in numeros[:OCR_PAGES_MAX]:
            if time.monotonic() >= fin:
                break
            page = pdf[n - 1]
            largeur, hauteur = page.get_size()
            echelle = min(200 / 72, (OCR_PIXELS_MAX / max(largeur * hauteur, 1)) ** 0.5)
            image = page.render(scale=echelle).to_pil()
            textes[n] = _ocr_image(image, fin)
            page.close()
    finally:
        pdf.close()
    return textes


def _pdf(contenu: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        lecteur = PdfReader(io.BytesIO(contenu))
        if lecteur.is_encrypted:
            raise ErreurExtraction("PDF protégé par un mot de passe.")
        pages = [(page.extract_text() or "").strip() for page in lecteur.pages]
    except PdfReadError:
        raise ErreurExtraction("PDF abîmé ou illisible.")
    scannees = [i for i, texte in enumerate(pages, 1) if len(texte) < TEXTE_PAGE_MIN]
    if scannees and ocr_disponible():
        for n, texte in _ocr_pages(contenu, scannees).items():
            if len(texte) > len(pages[n - 1]):
                pages[n - 1] = texte
    return "\n\n".join(f"[Page {i}]\n{texte}" for i, texte in enumerate(pages, 1) if texte)


def _excel(contenu: bytes) -> str:
    from openpyxl import load_workbook

    try:
        classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    except Exception:
        raise ErreurExtraction("Fichier Excel abîmé ou illisible.")
    blocs, nb_lignes = [], 0
    for feuille in classeur.worksheets:
        lignes = []
        for ligne in feuille.iter_rows(values_only=True):
            cellules = [str(c).strip() for c in ligne if c is not None and str(c).strip()]
            if cellules:
                lignes.append(" | ".join(cellules))
                nb_lignes += 1
            if nb_lignes >= LIGNES_EXCEL_MAX:
                break
        if lignes:
            blocs.append(f"[Feuille : {feuille.title}]\n" + "\n".join(lignes))
    classeur.close()
    return "\n\n".join(blocs)


def _word(contenu: bytes) -> str:
    import docx

    try:
        doc = docx.Document(io.BytesIO(contenu))
    except Exception:
        raise ErreurExtraction("Fichier Word abîmé ou illisible.")
    parties = [p.text for p in doc.paragraphs if p.text.strip()]
    for tableau in doc.tables:
        for ligne in tableau.rows:
            cellules = [c.text.strip() for c in ligne.cells if c.text.strip()]
            if cellules:
                parties.append(" | ".join(cellules))
    return "\n".join(parties)


def _csv(contenu: bytes) -> str:
    texte = _decoder(contenu)
    try:
        dialecte = csv.Sniffer().sniff(texte[:4096], delimiters=";,\t")
    except csv.Error:
        separateur = ";" if texte.count(";") > texte.count(",") else ","
        dialecte = type("Dialecte", (csv.excel,), {"delimiter": separateur})
    lignes = (" | ".join(c.strip() for c in ligne if c.strip()) for ligne in csv.reader(io.StringIO(texte), dialecte))
    return "\n".join(l for l in lignes if l)


def extraire_texte(extension: str, contenu: bytes) -> str:
    """Renvoie le texte du document, nettoyé. Lève ErreurExtraction si illisible."""
    lecteurs = {".pdf": _pdf, ".xlsx": _excel, ".docx": _word, ".csv": _csv, ".txt": _decoder,
                ".jpg": _image, ".jpeg": _image, ".png": _image}
    texte = lecteurs[extension](contenu)
    texte = re.sub(r"[ \t]+\n", "\n", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte).strip()
    return texte[:TEXTE_MAX]
