"""Règles métier officielles EN 16931 (Schematron de la Commission européenne, syntaxe CII), pour les tests.

EN16931-CII-validation.xslt vient de https://github.com/ConnectingEurope/eInvoicing-EN16931
(cii/xslt, commit 07682d7), licence EUPL 1.2 (LICENCE-EUPL.txt). Il s'exécute avec Saxon (saxonche) :
une plateforme agréée applique ces mêmes règles et rejette une facture qui en enfreint une.
"""
import re
from functools import lru_cache
from pathlib import Path

XSLT = Path(__file__).resolve().parent / "EN16931-CII-validation.xslt"


@lru_cache(maxsize=1)
def _validateur():
    from saxonche import PySaxonProcessor

    processeur = PySaxonProcessor(license=False)
    return processeur, processeur.new_xslt30_processor().compile_stylesheet(stylesheet_file=str(XSLT))


def violations(xml: bytes) -> list[str]:
    """Règles enfreintes (« BR-CO-10 : … »). Les avertissements (flag="warning") ne comptent pas."""
    processeur, executable = _validateur()
    svrl = executable.transform_to_string(xdm_node=processeur.parse_xml(xml_text=xml.decode("utf-8")))
    erreurs = []
    for bloc in re.findall(r"<svrl:failed-assert\b(.*?)</svrl:failed-assert>", svrl, flags=re.S):
        if 'flag="fatal"' not in bloc:
            continue
        ident = re.search(r'id="([^"]+)"', bloc)
        texte = re.search(r"<svrl:text>(.*?)</svrl:text>", bloc, flags=re.S)
        erreurs.append(f"{ident.group(1) if ident else '?'} : {' '.join((texte.group(1) if texte else '').split())}")
    return erreurs
