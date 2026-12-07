"""Découpage du texte d'un document en passages pour la recherche.

Le texte vient de services/extraction.py, qui marque les pages ("[Page 3]") et les
feuilles Excel ("[Feuille : Tarifs]"). On garde ce repère dans le contexte de chaque
passage, et on répète l'en-tête des tableaux pour que chaque passage se comprenne seul.
"""
import re
from dataclasses import dataclass

TAILLE_MAX = 600  # caractères par passage
LIGNES_MAX_LISTE = 8  # lignes par passage quand le texte est une liste (catalogue, tableau)
LIGNE_COURTE = 90  # longueur moyenne sous laquelle une section est vue comme une liste
VERSION = 2  # à augmenter quand le découpage change : les documents seront réindexés
_REPERE = re.compile(r"^\[(Page \d+|Feuille : .+)\]$")


@dataclass
class Passage:
    contexte: str
    contenu: str


def _couper_ligne(ligne: str) -> list[str]:
    """Coupe une ligne trop longue en phrases, puis en tranches si besoin."""
    if len(ligne) <= TAILLE_MAX:
        return [ligne]
    morceaux, courant = [], ""
    for phrase in re.split(r"(?<=[.!?;])\s+", ligne):
        while len(phrase) > TAILLE_MAX:
            morceaux.append(phrase[:TAILLE_MAX])
            phrase = phrase[TAILLE_MAX:]
        if courant and len(courant) + 1 + len(phrase) > TAILLE_MAX:
            morceaux.append(courant)
            courant = phrase
        else:
            courant = f"{courant} {phrase}".strip()
    if courant:
        morceaux.append(courant)
    return morceaux


def _sections(texte: str) -> list[tuple[str | None, list[str]]]:
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if not ligne:
            continue
        m = _REPERE.match(ligne)
        if m:
            sections.append((m.group(1), []))
        else:
            sections[-1][1].append(ligne)
    return [(nom, lignes) for nom, lignes in sections if lignes]


def decouper(texte: str | None, nom_document: str) -> list[Passage]:
    if not texte:
        return []
    passages: list[Passage] = []
    for section, lignes in _sections(texte):
        contexte = f"{nom_document} · {section}" if section else nom_document
        # Un tableau (Excel, CSV) : sa première ligne est l'en-tête, répété dans chaque passage
        en_tete = lignes[0] if " | " in lignes[0] and sum(" | " in l for l in lignes) > len(lignes) / 2 else None
        corps = lignes[1:] if en_tete else lignes
        prefixe = f"{en_tete}\n" if en_tete else ""
        # Une liste (lignes courtes) : passages de quelques lignes, pour que la ligne utile soit vite visible
        est_liste = en_tete is not None or (corps and sum(map(len, corps)) / len(corps) < LIGNE_COURTE)
        lignes_max = LIGNES_MAX_LISTE if est_liste else None

        courant: list[str] = []
        taille = len(prefixe)
        for ligne in corps:
            for bout in _couper_ligne(ligne):
                if courant and (taille + len(bout) + 1 > TAILLE_MAX or (lignes_max and len(courant) >= lignes_max)):
                    passages.append(Passage(contexte, prefixe + "\n".join(courant)))
                    courant, taille = [], len(prefixe)
                courant.append(bout)
                taille += len(bout) + 1
        if courant:
            passages.append(Passage(contexte, prefixe + "\n".join(courant)))
        elif en_tete:
            passages.append(Passage(contexte, en_tete))
    return passages
