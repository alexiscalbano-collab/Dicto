"""Polices des PDF, embarquées dans chaque fichier (obligatoire pour le PDF/A-3 de la facture électronique).

Liberation Sans a les mêmes dimensions qu'Helvetica : la mise en page ne change pas. Licence SIL OFL 1.1
(app/polices/LICENCE-OFL.txt), qui permet de l'embarquer dans un logiciel, même vendu.
"""
from pathlib import Path

from reportlab import rl_config
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus.tables import CellStyle

DOSSIER = Path(__file__).resolve().parent.parent / "polices"
NORMAL = "Liberation"
GRAS = "Liberation-Gras"

pdfmetrics.registerFont(TTFont(NORMAL, str(DOSSIER / "LiberationSans-Regular.ttf")))
pdfmetrics.registerFont(TTFont(GRAS, str(DOSSIER / "LiberationSans-Bold.ttf")))
pdfmetrics.registerFontFamily(NORMAL, normal=NORMAL, bold=GRAS, italic=NORMAL, boldItalic=GRAS)

# Polices par défaut de reportlab (Helvetica, non embarquée : refusée en PDF/A) : celle de départ de chaque
# page et celle des cellules de tableau, posée même quand la cellule ne contient que des paragraphes
rl_config.canvas_basefontname = NORMAL
CellStyle.fontname = NORMAL
