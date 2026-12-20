"""Démarrage guidé : trois étapes à la première connexion (entreprise, documents, premier devis),
avec des documents d'exemple chargés en un clic. Il disparaît quand tout est fait, ou si on le masque."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Devis, Document, Utilisateur
from app.security import utilisateur_courant
from app.services import exemples, stockage
from app.services.documents import enregistrer
from app.services.entreprise import champs_manquants, valeur

router = APIRouter(prefix="/demarrage", tags=["Démarrage guidé"])


class Etape(BaseModel):
    cle: str  # entreprise, documents, devis
    fait: bool


class Demarrage(BaseModel):
    etapes: list[Etape]
    termine: bool
    visible: bool  # à afficher sur l'accueil
    manquants: list[str]  # informations de l'entreprise encore à remplir
    exemples_charges: int  # documents d'exemple présents


def _exemples(db: Session, entreprise_id) -> list[Document]:
    return list(db.scalars(select(Document).where(
        Document.entreprise_id == entreprise_id, Document.nom.startswith(exemples.PREFIXE))).all())


def etat(db: Session, user: Utilisateur) -> Demarrage:
    e = user.entreprise
    manquants = champs_manquants(e)
    nb_docs = db.scalar(select(func.count()).select_from(Document).where(Document.entreprise_id == e.id)) or 0
    nb_devis = db.scalar(select(func.count()).select_from(Devis).where(Devis.entreprise_id == e.id)) or 0
    etapes = [Etape(cle="entreprise", fait=not manquants), Etape(cle="documents", fait=nb_docs > 0),
              Etape(cle="devis", fait=nb_devis > 0)]
    termine = all(x.fait for x in etapes)
    return Demarrage(etapes=etapes, termine=termine, visible=not termine and not e.demarrage_masque,
                     manquants=manquants, exemples_charges=len(_exemples(db, e.id)))


@router.get("", response_model=Demarrage)
def lire(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return etat(db, user)


@router.post("/exemples", response_model=Demarrage)
def charger_exemples(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Ajoute les documents d'exemple du métier de l'entreprise (une seule fois)."""
    if _exemples(db, user.entreprise_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Les documents d'exemple sont déjà dans vos documents.")
    for ex in exemples.pour(valeur(user.entreprise, "metier")):
        enregistrer(db, user, exemples.PREFIXE + ex.nom, ex.contenu.encode("utf-8"), ex.categorie)
    return etat(db, user)


@router.delete("/exemples", response_model=Demarrage)
def retirer_exemples(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Retire tous les documents d'exemple, quand on a ajouté les siens."""
    a_retirer = [d for d in _exemples(db, user.entreprise_id) if user.role == "patron" or d.ajoute_par_id == user.id]
    chemins = [d.chemin for d in a_retirer]
    for d in a_retirer:
        db.delete(d)
    db.commit()
    for chemin in chemins:
        stockage.supprimer(chemin)
    return etat(db, user)


@router.post("/masquer", response_model=Demarrage)
def masquer(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    user.entreprise.demarrage_masque = True
    db.commit()
    return etat(db, user)
