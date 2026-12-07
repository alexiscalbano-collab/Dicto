"""Contrôle des fichiers envoyés et extraction de leur texte.

Formats acceptés : PDF, Excel (.xlsx), Word (.docx), CSV, texte.
"""
import csv
import io
import re
import zipfile

from app.config import settings

FORMATS = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".csv": "text/csv",
    ".txt": "text/plain",
}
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
        raise FichierRefuse("Format non accepté. Formats possibles : PDF, Excel (.xlsx), Word (.docx), CSV, TXT.", 415)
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
    lecteurs = {".pdf": _pdf, ".xlsx": _excel, ".docx": _word, ".csv": _csv, ".txt": _decoder}
    texte = lecteurs[extension](contenu)
    texte = re.sub(r"[ \t]+\n", "\n", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte).strip()
    return texte[:TEXTE_MAX]
