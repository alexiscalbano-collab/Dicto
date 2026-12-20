"""Équipe : le patron invite des employés par e-mail, voit qui a accès et retire un accès.

Un employé prépare et envoie des devis avec les documents et les prix de l'entreprise.
Seul le patron modifie « Mon entreprise », gère l'équipe et voit tout l'export RGPD.
"""
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import security
from app.config import settings
from app.db import get_db
from app.models import Invitation, SessionAppareil, Utilisateur
from app.routers.auth import _connecte, _ip
from app.schemas import ReponseConnexion
from app.services import email as email_service

router = APIRouter(tags=["Équipe"])

VALIDITE_JOURS = 7
MEMBRES_MAX = 50


class NouvelleInvitation(BaseModel):
    email: EmailStr


class Membre(BaseModel):
    id: str
    email: str
    role: str
    moi: bool
    cree_le: datetime


class InvitationSortie(BaseModel):
    id: str
    email: str
    expire_le: datetime


class Equipe(BaseModel):
    membres: list[Membre]
    invitations: list[InvitationSortie]


class JetonInvitation(BaseModel):
    jeton: str = Field(max_length=200)


class Acceptation(JetonInvitation):
    mot_de_passe: str = Field(min_length=12, max_length=128)
    accepte_conditions: bool = False


class InfosInvitation(BaseModel):
    email: str
    entreprise: str


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _empreinte(id_invitation: uuid.UUID, secret: str) -> str:
    return security._empreinte(id_invitation, secret)


def _lire(db: Session, jeton: str) -> Invitation:
    try:
        id_inv, secret = jeton.split(".", 1)
        inv = db.get(Invitation, uuid.UUID(id_inv))
    except ValueError:
        inv = None
    if (
        inv is None or inv.utilisee or _utc(inv.expire_le) < datetime.now(timezone.utc)
        or not hmac.compare_digest(inv.empreinte, _empreinte(inv.id, secret))
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invitation expirée ou déjà utilisée. Demandez-en une nouvelle.")
    return inv


def _vue(db: Session, user: Utilisateur) -> Equipe:
    membres = sorted(user.entreprise.utilisateurs, key=lambda u: (u.role != "patron", u.created_at))
    maintenant = datetime.now(timezone.utc)
    invitations = [
        i for i in db.scalars(select(Invitation).where(Invitation.entreprise_id == user.entreprise_id).order_by(Invitation.created_at))
        if not i.utilisee and _utc(i.expire_le) > maintenant
    ]
    return Equipe(
        membres=[Membre(id=str(u.id), email=u.email, role=u.role, moi=u.id == user.id, cree_le=u.created_at) for u in membres],
        invitations=[InvitationSortie(id=str(i.id), email=i.email, expire_le=i.expire_le) for i in invitations],
    )


# ---------- Patron ----------

@router.get("/equipe", response_model=Equipe)
def equipe(user: Utilisateur = Depends(security.exiger_patron), db: Session = Depends(get_db)):
    return _vue(db, user)


@router.post("/equipe/invitations", response_model=Equipe, status_code=status.HTTP_201_CREATED)
def inviter(data: NouvelleInvitation, user: Utilisateur = Depends(security.exiger_patron), db: Session = Depends(get_db)):
    adresse = data.email.lower()
    cle = f"invitation:{user.entreprise_id}"
    security.limiteur.verifier(cle)
    if db.scalar(select(Utilisateur.id).where(Utilisateur.email == adresse)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette adresse a déjà un compte Dicto.")
    if len(user.entreprise.utilisateurs) >= MEMBRES_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{MEMBRES_MAX} personnes au plus par entreprise.")
    # Une seule invitation valable par adresse : la nouvelle remplace l'ancienne
    db.execute(update(Invitation).where(
        Invitation.entreprise_id == user.entreprise_id, Invitation.email == adresse, Invitation.utilisee.is_(False),
    ).values(utilisee=True))
    secret = secrets.token_urlsafe(32)
    inv = Invitation(
        id=uuid.uuid4(), entreprise_id=user.entreprise_id, email=adresse, invite_par_id=user.id,
        expire_le=datetime.now(timezone.utc) + timedelta(days=VALIDITE_JOURS),
    )
    inv.empreinte = _empreinte(inv.id, secret)
    db.add(inv)
    db.commit()
    try:
        email_service.envoyer_invitation(
            adresse, " ".join(user.entreprise.nom.split()), user.email,
            f"{settings.frontend_url}/invitation#jeton={inv.id}.{secret}",
        )
    except email_service.EnvoiImpossible as e:
        db.delete(inv)
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))
    security.limiteur.echec(cle)  # 5 invitations par quart d'heure au plus
    return _vue(db, user)


@router.delete("/equipe/invitations/{invitation_id:uuid}", response_model=Equipe)
def annuler(invitation_id: uuid.UUID, user: Utilisateur = Depends(security.exiger_patron), db: Session = Depends(get_db)):
    inv = db.get(Invitation, invitation_id)
    if inv is None or inv.entreprise_id != user.entreprise_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation introuvable")
    inv.utilisee = True
    db.commit()
    return _vue(db, user)


@router.delete("/equipe/membres/{membre_id:uuid}", response_model=Equipe)
def retirer(membre_id: uuid.UUID, user: Utilisateur = Depends(security.exiger_patron), db: Session = Depends(get_db)):
    """Retire l'accès d'un employé : son compte est supprimé, ses devis et documents restent à l'entreprise."""
    membre = db.get(Utilisateur, membre_id)
    if membre is None or membre.entreprise_id != user.entreprise_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Personne introuvable")
    if membre.role == "patron":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le compte du patron ne peut pas être retiré.")
    db.execute(update(SessionAppareil).where(SessionAppareil.utilisateur_id == membre.id).values(revoquee=True))
    db.delete(membre)
    db.commit()
    db.refresh(user)
    return _vue(db, user)


# ---------- Personne invitée (sans compte) ----------

@router.post("/auth/invitation/infos", response_model=InfosInvitation)
def infos(data: JetonInvitation, request: Request, db: Session = Depends(get_db)):
    cle = f"invitation-ip:{_ip(request)}"
    security.limiteur.verifier(cle)
    try:
        inv = _lire(db, data.jeton)
    except HTTPException:
        security.limiteur.echec(cle)
        raise
    return InfosInvitation(email=inv.email, entreprise=inv.entreprise.nom)


@router.post("/auth/invitation", response_model=ReponseConnexion, status_code=status.HTTP_201_CREATED)
def accepter(data: Acceptation, request: Request, response: Response, db: Session = Depends(get_db)):
    """Crée le compte de l'employé (même entreprise, rôle « employe ») et ouvre sa session."""
    cle = f"invitation-ip:{_ip(request)}"
    security.limiteur.verifier(cle)
    try:
        inv = _lire(db, data.jeton)
    except HTTPException:
        security.limiteur.echec(cle)
        raise
    existant = db.scalar(select(Utilisateur).where(Utilisateur.email == inv.email))
    if existant is not None and security.compte_en_attente(existant):
        db.delete(existant.entreprise)  # inscription jamais confirmée avec cette adresse : l'invitation l'emporte
        db.flush()
    elif existant is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail.")
    user = Utilisateur(
        entreprise_id=inv.entreprise_id, email=inv.email, role="employe",
        mot_de_passe=security.hasher_mot_de_passe(data.mot_de_passe),
    )
    security.marquer_email_verifie(user)  # le lien d'invitation est arrivé dans sa boîte
    security.enregistrer_acceptation(user, data.accepte_conditions)
    inv.utilisee = True
    db.add(user)
    db.commit()
    return _connecte(response, request, db, user)
