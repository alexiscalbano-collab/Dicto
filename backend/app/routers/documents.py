"""Documents du professionnel : envoi, liste, aperçu du texte, téléchargement, suppression.

Chaque document appartient à une entreprise : toute lecture par id passe par
security.verifier_appartenance() (404 si le document est à une autre entreprise).
"""
import hashlib
import logging
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import security
from app.config import settings
from app.db import get_db
from app.models import Document, Utilisateur
from app.schemas import BilanIndexation, Categorie, DocumentDetail, DocumentOut, ModificationDocument, ResultatRecherche
from app.services import extraction, rag, stockage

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
        nb_morceaux=d.nb_morceaux or 0,
        a_preparer=rag.a_preparer(d),
        created_at=d.created_at,
    )


def _document(db: Session, document_id: uuid.UUID, user: Utilisateur) -> Document:
    d = db.get(Document, document_id)
    security.verifier_appartenance(d, user)
    return d


def _indexer_sans_bloquer(db: Session, doc: Document) -> None:
    """Indexe pour la recherche ; si ça échoue (modèle pas encore téléchargé, hors ligne...),
    le document est gardé et pourra être indexé plus tard via /documents/reindexer."""
    try:
        rag.indexer(db, doc)
    except Exception:
        log.exception("Indexation impossible pour le document %s", doc.id)
        doc.nb_morceaux, doc.version_index = 0, None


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
    return _sortie(enregistrer(db, user, nom, contenu, categorie))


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


@router.get("", response_model=list[DocumentOut])
def lister(user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    docs = db.scalars(
        select(Document).where(Document.entreprise_id == user.entreprise_id).order_by(Document.created_at.desc())
    )
    return [_sortie(d) for d in docs]


@router.get("/recherche", response_model=list[ResultatRecherche])
def rechercher(
    q: str = Query(min_length=2, max_length=500),
    k: int = Query(5, ge=1, le=20),
    user: Utilisateur = Depends(security.utilisateur_courant),
    db: Session = Depends(get_db),
):
    """Les passages des documents de l'entreprise les plus utiles pour la question (ce que l'IA lira)."""
    try:
        return rag.rechercher(db, user.entreprise_id, q, k=k)
    except RuntimeError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))


@router.post("/reindexer", response_model=BilanIndexation)
def reindexer(
    tout: bool = False, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)
):
    """Indexe les documents à préparer (jamais indexés, ou avec un ancien découpage ou modèle) ; ?tout=true : tous."""
    docs = db.scalars(select(Document).where(Document.entreprise_id == user.entreprise_id, Document.statut == "pret")).all()
    a_faire = [d for d in docs if tout or rag.a_preparer(d)]
    passages = sum(rag.indexer(db, d) for d in a_faire)
    db.commit()
    return BilanIndexation(documents=len(a_faire), passages=passages)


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
