"""RAG : indexation des documents et recherche des passages utiles.

Recherche hybride, pour chaque passage de l'entreprise :
- score de sens : similarité entre les embeddings de la question et du passage ;
- score de mots : part des mots de la question présents dans le passage, les mots
  rares (références, dimensions) comptant plus que les mots courants.
Le score final combine les deux. Les références « REC-120 » ou les dimensions
« 120x90 » ressortent donc toujours, et les formulations différentes aussi.
"""
import math
import uuid
from collections import Counter

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, Morceau
from app.services import decoupage, embeddings
from app.services.decoupage import decouper

POIDS_SENS = 0.6
POIDS_MOTS = 0.4
SCORE_MIN = 0.15


def version_actuelle() -> str:
    """Identifie la façon d'indexer : si elle change (découpage ou modèle), il faut réindexer."""
    return f"decoupage-{decoupage.VERSION}|{settings.embeddings_fournisseur}:{settings.embeddings_modele}"


def a_preparer(doc: Document) -> bool:
    """Document lisible mais pas (ou plus) indexé avec la version actuelle."""
    return doc.statut == "pret" and (not doc.nb_morceaux or doc.version_index != version_actuelle())


def _texte_a_encoder(contexte: str, contenu: str) -> str:
    return f"{contexte}\n{contenu}"


def indexer(db: Session, doc: Document) -> int:
    """(Ré)indexe un document : découpe son texte et calcule les vecteurs. Ne fait pas le commit."""
    db.execute(delete(Morceau).where(Morceau.document_id == doc.id))
    passages = decouper(doc.texte, doc.nom) if doc.statut == "pret" else []
    if passages:
        vecteurs = embeddings.obtenir().encoder([_texte_a_encoder(p.contexte, p.contenu) for p in passages])
        for i, (p, v) in enumerate(zip(passages, vecteurs)):
            db.add(
                Morceau(
                    document_id=doc.id,
                    entreprise_id=doc.entreprise_id,
                    position=i,
                    contexte=p.contexte[:500],
                    contenu=p.contenu,
                    vecteur=v.astype(np.float32).tobytes(),
                )
            )
    doc.nb_morceaux = len(passages)
    doc.version_index = version_actuelle()
    return len(passages)


def rechercher(
    db: Session, entreprise_id: uuid.UUID, requete: str, k: int = 5, categories: list[str] | None = None,
    exclure: list[str] | None = None,
) -> list[dict]:
    """Les k passages les plus utiles pour la requête, parmi les documents de l'entreprise uniquement."""
    requete = requete.strip()
    if not requete:
        return []
    filtre = select(Morceau, Document).join(Document).where(Morceau.entreprise_id == entreprise_id)
    if categories:
        filtre = filtre.where(Document.categorie.in_(categories))
    if exclure:
        filtre = filtre.where(Document.categorie.not_in(exclure))
    lignes = db.execute(filtre).all()
    if not lignes:
        return []

    # Score de sens
    matrice = np.vstack([np.frombuffer(m.vecteur, dtype=np.float32) for m, _ in lignes])
    q = embeddings.obtenir().encoder([requete])[0]
    if q.shape[0] != matrice.shape[1]:
        raise RuntimeError("Les documents ont été indexés avec un autre modèle : relancez la réindexation.")
    sens = np.clip(matrice @ q, 0, 1)

    # Score de mots, pondéré par la rareté (IDF) dans les documents de l'entreprise
    mots_passages = [set(embeddings.mots(f"{m.contexte} {m.contenu}")) for m, _ in lignes]
    frequence = Counter(mot for ensemble in mots_passages for mot in ensemble)
    n = len(lignes)
    mots_requete = set(embeddings.mots(requete))
    poids = {mot: math.log(1 + n / (1 + frequence[mot])) for mot in mots_requete}
    total = sum(poids.values()) or 1
    mots_score = np.array([sum(p for mot, p in poids.items() if mot in ensemble) / total for ensemble in mots_passages])

    scores = POIDS_SENS * sens + POIDS_MOTS * mots_score
    meilleurs = [i for i in np.argsort(-scores)[:k] if scores[i] >= SCORE_MIN]
    return [
        {
            "document_id": doc.id,
            "nom": doc.nom,
            "categorie": doc.categorie,
            "contexte": m.contexte,
            "contenu": m.contenu,
            "score": round(float(scores[i]), 3),
        }
        for i in meilleurs
        for m, doc in [lignes[i]]
    ]
