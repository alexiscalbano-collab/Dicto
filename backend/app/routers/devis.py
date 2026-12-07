from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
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


AUDIO_MAX_MO = 25
# Formats produits par les navigateurs (Safari : mp4/aac, Chrome et Firefox : webm/ogg) et fichiers courants
FORMATS_AUDIO = {
    "audio/webm": ".webm",
    "audio/mp4": ".mp4",
    "audio/x-m4a": ".m4a",
    "audio/m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
}


class EtatTranscription(BaseModel):
    disponible: bool
    moteur: str
    message: str | None = None


@router.get("/transcription/etat", response_model=EtatTranscription)
def etat_transcription(user: Utilisateur = Depends(utilisateur_courant)):
    """Le moteur de dictée est-il prêt ? (sinon, message qui dit quoi installer)"""
    e = transcription.etat()
    return EtatTranscription(disponible=e.disponible, moteur=e.moteur, message=e.message)


@router.post("/transcrire")
def transcrire(audio: UploadFile, user: Utilisateur = Depends(utilisateur_courant)):
    """Transcrit une dictée. Rien n'est conservé : ni l'audio, ni le texte."""
    type_audio = (audio.content_type or "").split(";")[0].strip().lower()
    extension = FORMATS_AUDIO.get(type_audio)
    if extension is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Format audio non accepté.")
    contenu = audio.file.read(AUDIO_MAX_MO * 1024 * 1024 + 1)
    if not contenu:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Enregistrement vide.")
    if len(contenu) > AUDIO_MAX_MO * 1024 * 1024:
        raise HTTPException(413, f"Enregistrement trop lourd ({AUDIO_MAX_MO} Mo maximum).")
    try:
        texte = transcription.transcrire(contenu, extension)
    except transcription.TranscriptionIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except transcription.TranscriptionImpossible as e:
        raise HTTPException(422, str(e))
    return {"transcription": texte}


@router.post("/generer", response_model=DevisGenere)
def generer(demande: Demande, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    contexte = rag.rechercher(db, user.entreprise_id, demande.transcription, k=8)
    return llm.generer_devis(demande.transcription, contexte)
