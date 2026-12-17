"""Assistant : le professionnel pose une question, la réponse vient UNIQUEMENT de ses documents.

1. Recherche des passages utiles (la même recherche que pour les devis).
2. Le modèle répond en citant les numéros des passages, au format JSON imposé.
3. Le code vérifie : sources existantes, et chaque montant de la réponse retrouvé dans une source citée.
   Sinon la réponse est signalée « à vérifier ». Sans passage utile, on ne demande rien au modèle.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.metiers import profil
from app.models import Utilisateur
from app.security import utilisateur_courant
from app.services import llm, rag
from app.services.devis import nombres

router = APIRouter(prefix="/assistant", tags=["Assistant"])

PASSAGES = 6
RIEN_TROUVE = "Je ne trouve rien à ce sujet dans vos documents. Ajoutez le document qui en parle dans « Documents »."

def systeme(metier: str | None) -> str:
    return f"""Tu assistes {profil(metier).qui}. Tu réponds à sa question UNIQUEMENT avec les extraits \
numérotés de SES documents (catalogue, tarifs, anciens devis, CGV).

Règles :
1. Réponse courte (3 phrases au plus), en français, en vouvoyant, sans formule de politesse.
2. Recopie les prix, références et conditions tels qu'ils sont écrits. N'invente aucun montant, \
aucune remise ni différence de prix, et ne fais aucun calcul.
3. "sources" = numéros des extraits utilisés. Ne mets ni ces numéros ni les noms des documents dans "reponse".
4. Si les extraits ne permettent pas de répondre : "trouve" = false et "reponse" = "".
5. Réponds uniquement avec le JSON demandé."""

SCHEMA = {
    "type": "object",
    "properties": {
        "trouve": {"type": "boolean"},
        "reponse": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["trouve", "reponse", "sources"],
}


# « [1] CGV – Plomberie Martin… » en fin de réponse, « (extrait 2) », « [3] » au fil du texte
LIGNE_CITATION = re.compile(r"^\s*(?:sources?\s*:?\s*)?\[\d+\].*$", re.IGNORECASE | re.MULTILINE)
RENVOI = re.compile(r"\s*(?:\[\d+(?:\s*,\s*\d+)*\]|\((?:extraits?|sources?|document)\s*\d+(?:\s*(?:,|et)\s*\d+)*\))", re.IGNORECASE)


def sans_citations(texte: str) -> str:
    """Les sources s'affichent sous la réponse : pas besoin de les répéter dans le texte."""
    propre = RENVOI.sub("", LIGNE_CITATION.sub("", texte))
    propre = re.sub(r"\n{3,}", "\n\n", propre).strip()
    return propre


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Source(BaseModel):
    document_id: str
    nom: str
    contexte: str
    extrait: str


class Reponse(BaseModel):
    reponse: str
    trouve: bool
    verifie: bool  # tous les montants de la réponse figurent dans les sources citées
    sources: list[Source]
    moteur: str | None


@router.post("", response_model=Reponse)
def demander(q: Question, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    passages = rag.rechercher(db, user.entreprise_id, q.question, k=PASSAGES)
    if not passages:
        return Reponse(reponse=RIEN_TROUVE, trouve=False, verifie=True, sources=[], moteur=None)

    numerotes = "\n\n".join(
        f"[{i}] {p['nom']}{' · ' + p['contexte'] if p['contexte'] and p['contexte'] != p['nom'] else ''}\n{p['contenu']}"
        for i, p in enumerate(passages, 1)
    )
    try:
        brut = llm.appeler_json(systeme(user.entreprise.metier), f"EXTRAITS :\n\n{numerotes}\n\nQUESTION : {q.question.strip()}", SCHEMA)
    except llm.LLMIndisponible as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except llm.ReponseInvalide:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "L'IA a mal répondu. Reformulez la question.")

    texte = sans_citations(str(brut.get("reponse") or ""))[:1500]
    cites = []
    for n in brut.get("sources") or []:
        if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(passages) and n not in cites:
            cites.append(n)
    if not brut.get("trouve") or not texte:
        return Reponse(reponse=RIEN_TROUVE, trouve=False, verifie=True, sources=[], moteur=settings.llm_fournisseur)

    sources = [passages[n - 1] for n in cites] or passages[:1]
    # Chaque montant de la réponse doit être écrit dans une source citée (ou venir de la question)
    connus = nombres(q.question).union(*(nombres(p["contenu"]) for p in sources))
    verifie = bool(cites) and nombres(texte) <= connus
    return Reponse(
        reponse=texte,
        trouve=True,
        verifie=verifie,
        sources=[Source(document_id=str(p["document_id"]), nom=p["nom"], contexte=p["contexte"], extrait=p["contenu"]) for p in sources],
        moteur=settings.llm_fournisseur,
    )
