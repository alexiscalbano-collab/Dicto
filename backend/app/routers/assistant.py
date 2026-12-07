from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.models import Utilisateur
from app.security import utilisateur_courant
from app.services import llm, rag

router = APIRouter(prefix="/assistant", tags=["Assistant"])


class Question(BaseModel):
    question: str


@router.post("")
def demander(q: Question, user: Utilisateur = Depends(utilisateur_courant)):
    contexte = rag.rechercher(str(user.entreprise_id), q.question, k=5)
    return llm.repondre(q.question, contexte)
