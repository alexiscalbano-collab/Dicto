"""Embeddings : transforment un texte en vecteur pour comparer les sens.

- "local" (par défaut) : modèle model2vec multilingue qui tourne sur le serveur.
  Aucun texte d'artisan n'est envoyé à un service extérieur. Le modèle est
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
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def mots(texte: str) -> list[str]:
    """Mots utiles d'un texte. « 120x90 » donne aussi « 120 » et « 90 »."""
    resultat = []
    for mot in re.findall(r"[a-z0-9]+(?:[x\-][a-z0-9]+)*", normaliser(texte)):
        resultat.append(mot)
        if re.search(r"[x\-]", mot):
            resultat.extend(p for p in re.split(r"[x\-]", mot) if p)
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
