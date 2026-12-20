"""Documents : vérification, extraction du texte (OCR compris), indexation et enregistrement d'un fichier envoyé
ou d'un document d'exemple. Les routes sont dans app/routers/documents.py.
"""
import hashlib
import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Utilisateur
from app.services import extraction, rag, stockage

log = logging.getLogger("dicto.documents")
TEXTE_MIN = 20  # en dessous, on considère qu'aucun texte n'a été trouvé


def _indexer_sans_bloquer(db: Session, doc: Document) -> None:
    """Indexe pour la recherche ; si ça échoue (modèle pas encore téléchargé, hors ligne...),
    le document est gardé et pourra être indexé plus tard via /documents/reindexer."""
    try:
        rag.indexer(db, doc)
    except Exception:
        log.exception("Indexation impossible pour le document %s", doc.id)
        doc.nb_morceaux, doc.version_index = 0, None


def enregistrer(db: Session, user: Utilisateur, nom: str, contenu: bytes, categorie: str) -> Document:
    """Vérifie, extrait le texte, indexe et enregistre un document (envoi ou documents d'exemple)."""
    try:
        ext = extraction.verifier(nom, contenu)
    except extraction.FichierRefuse as e:
        raise HTTPException(e.code, str(e))

    empreinte = hashlib.sha256(contenu).hexdigest()
    doublon = db.scalar(select(Document).where(Document.entreprise_id == user.entreprise_id, Document.empreinte == empreinte))
    if doublon:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ce fichier est déjà dans vos documents (« {doublon.nom} »).")

    doc = Document(
        id=uuid.uuid4(),
        entreprise_id=user.entreprise_id,
        ajoute_par_id=user.id,
        nom=nom,
        categorie=categorie,
        extension=ext,
        taille=len(contenu),
        empreinte=empreinte,
    )
    doc.chemin = stockage.chemin_relatif(user.entreprise_id, doc.id, ext)

    try:
        texte = extraction.extraire_texte(ext, contenu)
        if len(texte) < TEXTE_MIN:
            doc.statut, doc.message = "vide", (
                "Aucun texte lisible trouvé. Pour un scan ou une photo, essayez une image plus nette et bien droite."
                if extraction.ocr_disponible() else "Aucun texte trouvé : la lecture des scans et des photos n'est pas installée sur ce serveur."
            )
            texte = texte or None
        else:
            doc.statut = "pret"
    except extraction.ErreurExtraction as e:
        texte, doc.statut, doc.message = None, "erreur", str(e)
    except Exception:
        # Lecture inattendue (librairie absente, fichier exotique...) : le document est gardé,
        # marqué illisible, et l'erreur complète va dans les logs (sans le contenu du fichier).
        log.exception("Extraction impossible pour un fichier %s", ext)
        texte, doc.statut, doc.message = None, "erreur", "Lecture impossible pour le moment. Réessayez plus tard ou envoyez-le dans un autre format."

    doc.texte = texte
    doc.nb_caracteres = len(texte or "")
    stockage.enregistrer(doc.chemin, contenu)
    db.add(doc)
    _indexer_sans_bloquer(db, doc)
    try:
        db.commit()
    except Exception:
        stockage.supprimer(doc.chemin)  # pas de fichier orphelin si la base refuse
        raise
    return doc
