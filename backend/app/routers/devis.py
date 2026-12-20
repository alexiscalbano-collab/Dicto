from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.metiers import profil
from app.models import Utilisateur
from app.security import utilisateur_courant
from app.services import devis as redaction
from app.services import llm, transcription

router = APIRouter(prefix="/devis", tags=["Devis"])


class Demande(BaseModel):
    transcription: str = Field(min_length=5, max_length=8000)


class Source(BaseModel):
    document_id: str
    nom: str
    extrait: str


class Ligne(BaseModel):
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    total_ht: float
    statut: Literal["ok", "a_verifier", "a_completer"]
    remarque: str | None = None
    source: Source | None = None


class Suggestion(BaseModel):
    libelle: str
    raison: str


class DevisPropose(BaseModel):
    titre: str
    client: str
    adresse: str
    delai: str
    lignes: list[Ligne]
    suggestions: list[Suggestion]
    taux_tva: float
    total_ht: float
    total_tva: float
    total_ttc: float
    total_a_verifier: float  # lignes chiffrées mais non vérifiées : hors total
    a_revoir: int
    moteur: str


class EtatMoteur(BaseModel):
    disponible: bool
    moteur: str
    message: str | None = None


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


@router.get("/transcription/etat", response_model=EtatMoteur)
def etat_transcription(user: Utilisateur = Depends(utilisateur_courant)):
    """Le moteur de dictée est-il prêt ? (sinon, message qui dit quoi installer)"""
    e = transcription.etat()
    return EtatMoteur(disponible=e.disponible, moteur=e.moteur, message=e.message)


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
        texte = transcription.transcrire(contenu, extension, profil(user.entreprise.metier).vocabulaire)
    except transcription.TranscriptionIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except transcription.TranscriptionImpossible as e:
        raise HTTPException(422, str(e))
    return {"transcription": texte}


@router.get("/generation/etat", response_model=EtatMoteur)
def etat_generation(user: Utilisateur = Depends(utilisateur_courant)):
    """Le moteur de rédaction est-il prêt ? (sinon, message qui dit quoi faire)"""
    disponible, moteur, message = llm.etat()
    return EtatMoteur(disponible=disponible, moteur=moteur, message=message)


@router.post("/generer", response_model=DevisPropose)
def generer(demande: Demande, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Brouillon de devis : lignes rédigées par l'IA, prix vérifiés dans les documents, totaux calculés."""
    try:
        return redaction.rediger(db, user.entreprise_id, demande.transcription, user.entreprise.metier,
                                  user.entreprise.metier_precision)
    except llm.LLMIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except llm.ReponseInvalide:
        raise HTTPException(502, "L'IA a mal répondu. Réessayez.")
