"""Embeddings : transforment un texte en vecteur pour comparer les sens.

- "local" (par défaut) : modèle model2vec multilingue qui tourne sur le serveur.
  Aucun texte de l'utilisateur n'est envoyé à un service extérieur. Le modèle est
  téléchargé depuis Hugging Face au premier usage, puis gardé en cache.
- "mots_cles" : vecteurs construits à partir des mots (hachage), sans modèle.
  Sert aux tests et de secours ; ne comprend pas les synonymes.
"""
import hashlib
import re
import unicodedata
from functools import lru_cache

import numpy as np

from app.config import settings


def normaliser(texte: str) -> str:
    """Minuscules, sans accents : « Faïence » -> « faience »."""
    texte = unicodedata.normalize("NFKD", texte.lower()).replace("×", "x")  # « 120×90 » comme « 120x90 »
    return "".join(c for c in texte if not unicodedata.combining(c))


# Mots trop courants pour aider à trouver un passage
MOTS_VIDES = frozenset(
    "le la les l de des du d un une et en au aux a par pour sur avec dans ou que qui est ce cette ces son sa ses mon ma mes".split()
)


def mots(texte: str) -> list[str]:
    """Mots utiles d'un texte, sans les mots vides.

    « REC-120 » donne aussi « rec » et « 120 » ; une dimension « 120x90 » donne aussi « 120 » et « 90 ».
    Le « x » ne sépare que deux nombres : « FIX90 » reste un seul mot.
    """
    resultat = []
    for mot in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", normaliser(texte)):
        morceaux = mot.split("-") if "-" in mot else []
        for m in [mot, *morceaux]:
            if m in MOTS_VIDES:
                continue
            resultat.append(m)
            dimension = re.fullmatch(r"(\d+)x(\d+)", m)
            if dimension:
                resultat.extend(dimension.groups())
    return resultat


def _normer(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    normes = np.linalg.norm(v, axis=1, keepdims=True)
    normes[normes == 0] = 1
    return v / normes


class EmbeddeurMotsCles:
    dimension = 512

    def encoder(self, textes: list[str]) -> np.ndarray:
        v = np.zeros((len(textes), self.dimension), dtype=np.float32)
        for i, texte in enumerate(textes):
            for mot in mots(texte):
                h = int(hashlib.md5(mot.encode()).hexdigest(), 16)
                v[i, h % self.dimension] += 1 if (h >> 64) % 2 else -1
        return _normer(v)


class EmbeddeurLocal:
    def __init__(self, modele: str):
        from model2vec import StaticModel  # import tardif : le modèle n'est chargé qu'au premier usage

        self._modele = StaticModel.from_pretrained(modele)

    def encoder(self, textes: list[str]) -> np.ndarray:
        return _normer(self._modele.encode(textes))


@lru_cache(maxsize=1)
def obtenir():
    if settings.embeddings_fournisseur == "mots_cles":
        return EmbeddeurMotsCles()
    if settings.embeddings_fournisseur == "local":
        return EmbeddeurLocal(settings.embeddings_modele)
    raise ValueError(f"Fournisseur d'embeddings inconnu : {settings.embeddings_fournisseur}")
