from fastapi import APIRouter, Depends, Form, UploadFile

from app.models import Utilisateur
from app.security import utilisateur_courant
from app.services import rag

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("")
async def ajouter(fichier: UploadFile, categorie: str = Form(...), user: Utilisateur = Depends(utilisateur_courant)):
    """Upload d'un doc (PDF, Excel) puis découpage + embeddings."""
    contenu = await fichier.read()
    nb_chunks = rag.indexer(str(user.entreprise_id), fichier.filename or "doc", categorie, contenu)
    return {"nom": fichier.filename, "chunks": nb_chunks}


@router.get("")
def lister(user: Utilisateur = Depends(utilisateur_courant)):
    # TODO : lister les documents de l'entreprise
    return []
