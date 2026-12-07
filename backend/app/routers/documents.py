"""Documents de l'artisan : envoi, liste, aperçu du texte, téléchargement, suppression.

Chaque document appartient à une entreprise : toute lecture par id passe par
security.verifier_appartenance() (404 si le document est à une autre entreprise).
"""
import hashlib
import logging
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import security
from app.config import settings
from app.db import get_db
from app.models import Document, Utilisateur
from app.schemas import Categorie, DocumentDetail, DocumentOut, ModificationDocument
from app.services import extraction, stockage

router = APIRouter(prefix="/documents", tags=["Documents"])
log = logging.getLogger("dicto.documents")

APERCU_MAX = 3000
TEXTE_MIN = 20  # en dessous, on considère qu'aucun texte n'a été trouvé


def _sortie(d: Document) -> DocumentOut:
    return DocumentOut(
        id=d.id,
        nom=d.nom,
        categorie=d.categorie,
        extension=d.extension,
        taille=d.taille,
        statut=d.statut,
        message=d.message,
        nb_caracteres=d.nb_caracteres,
        created_at=d.created_at,
    )


def _document(db: Session, document_id: uuid.UUID, user: Utilisateur) -> Document:
    d = db.get(Document, document_id)
    security.verifier_appartenance(d, user)
    return d


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def ajouter(
    fichier: UploadFile,
    categorie: Categorie = Form(...),
    user: Utilisateur = Depends(security.utilisateur_courant),
    db: Session = Depends(get_db),
):
    """Enregistre le fichier et en extrait le texte (servira au RAG)."""
    nom = (fichier.filename or "document").strip()[:255]
    # On lit au plus la taille max + 1 octet : un fichier énorme n'est jamais chargé en entier
    contenu = fichier.file.read(settings.taille_max_document_mo * 1024 * 1024 + 1)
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
            doc.statut, doc.message = "vide", "Aucun texte trouvé. S'il s'agit d'un scan ou d'une photo, la lecture des images arrivera bientôt."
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
    try:
        db.commit()
    except Exception:
        stockage.supprimer(doc.chemin)  # pas de fichier orphelin si la base refuse
        raise
    return _sortie(doc)


@router.get("", response_model=list[DocumentOut])
def lister(user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    docs = db.scalars(
        select(Document).where(Document.entreprise_id == user.entreprise_id).order_by(Document.created_at.desc())
    )
    return [_sortie(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentDetail)
def detail(document_id: uuid.UUID, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    d = _document(db, document_id, user)
    texte = d.texte or ""
    return DocumentDetail(**_sortie(d).model_dump(), apercu=texte[:APERCU_MAX] or None, apercu_tronque=len(texte) > APERCU_MAX)


@router.get("/{document_id}/fichier")
def telecharger(document_id: uuid.UUID, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    d = _document(db, document_id, user)
    chemin = stockage.chemin_absolu(d.chemin)
    if not chemin.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    return FileResponse(chemin, media_type=extraction.FORMATS[d.extension], filename=d.nom)


def _verifier_droit_modification(d: Document, user: Utilisateur) -> None:
    if user.role != "patron" and d.ajoute_par_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul le patron peut modifier les documents des autres")


@router.patch("/{document_id}", response_model=DocumentOut)
def modifier(
    document_id: uuid.UUID,
    data: ModificationDocument,
    user: Utilisateur = Depends(security.utilisateur_courant),
    db: Session = Depends(get_db),
):
    """Change la catégorie d'un document."""
    d = _document(db, document_id, user)
    _verifier_droit_modification(d, user)
    d.categorie = data.categorie
    db.commit()
    return _sortie(d)


@router.delete("/{document_id}")
def supprimer(document_id: uuid.UUID, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Le patron peut supprimer tous les documents, un employé seulement les siens."""
    d = _document(db, document_id, user)
    _verifier_droit_modification(d, user)
    chemin = d.chemin
    db.delete(d)
    db.commit()
    stockage.supprimer(chemin)
    return {"supprime": True}
