from fastapi import APIRouter, Depends, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Utilisateur
from app.security import utilisateur_courant
from app.services import llm, rag, transcription

router = APIRouter(prefix="/devis", tags=["Devis"])


class Ligne(BaseModel):
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    source: str | None = None


class DevisGenere(BaseModel):
    titre: str
    lignes: list[Ligne]
    suggestions: list[Ligne] = []
    taux_tva: float = 10.0


class Demande(BaseModel):
    transcription: str


@router.post("/transcrire")
async def transcrire(audio: UploadFile, user: Utilisateur = Depends(utilisateur_courant)):
    texte = await transcription.transcrire(audio)
    return {"transcription": texte}


@router.post("/generer", response_model=DevisGenere)
def generer(demande: Demande, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    contexte = rag.rechercher(db, user.entreprise_id, demande.transcription, k=8)
    return llm.generer_devis(demande.transcription, contexte)
