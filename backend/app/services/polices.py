"""Polices des PDF, embarquées dans chaque fichier (obligatoire pour le PDF/A-3 de la facture électronique).

Liberation Sans a les mêmes dimensions qu'Helvetica : la mise en page ne change pas. Licence SIL OFL 1.1
(app/polices/LICENCE-OFL.txt), qui permet de l'embarquer dans un logiciel, même vendu.
"""
import unicodedata
from pathlib import Path

from reportlab import rl_config
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus.tables import CellStyle

DOSSIER = Path(__file__).resolve().parent.parent / "polices"
NORMAL = "Liberation"
GRAS = "Liberation-Gras"
ITALIQUE = "Liberation-Italique"  # les traductions des documents bilingues

pdfmetrics.registerFont(TTFont(NORMAL, str(DOSSIER / "LiberationSans-Regular.ttf")))
pdfmetrics.registerFont(TTFont(GRAS, str(DOSSIER / "LiberationSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont(ITALIQUE, str(DOSSIER / "LiberationSans-Italic.ttf")))
pdfmetrics.registerFontFamily(NORMAL, normal=NORMAL, bold=GRAS, italic=ITALIQUE, boldItalic=GRAS)

# Polices par défaut de reportlab (Helvetica, non embarquée : refusée en PDF/A) : celle de départ de chaque
# page et celle des cellules de tableau, posée même quand la cellule ne contient que des paragraphes
rl_config.canvas_basefontname = NORMAL
CellStyle.fontname = NORMAL


# Caractères que la police ne sait pas dessiner (émojis, ✓…) : sans ce filtre, ils sortent en case vide, ce que
# PDF/A interdit (glyphe .notdef). Quelques-uns ont un équivalent lisible ; les autres sont retirés.
_GLYPHES = (set(pdfmetrics.getFont(NORMAL).face.charToGlyph) & set(pdfmetrics.getFont(GRAS).face.charToGlyph)
            & set(pdfmetrics.getFont(ITALIQUE).face.charToGlyph))
_EQUIVALENTS = {"✓": "oui", "✔": "oui", "✗": "non", "✘": "non", "→": "->", "⇒": "=>", "≥": ">=", "≤": "<="}


def lisible(texte: str) -> str:
    """Texte que la police embarquée peut afficher en entier."""
    sortie = []
    for c in unicodedata.normalize("NFC", texte or ""):
        if ord(c) in _GLYPHES or c in "\n\t":
            sortie.append(c)
        elif c in _EQUIVALENTS:
            sortie.append(_EQUIVALENTS[c])
    return "".join(sortie)
