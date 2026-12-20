"""Espace d'administration de Dicto, réservé aux adresses de ADMIN_EMAILS avec la double authentification.

L'administrateur gère les comptes : formules (dont l'accès offert à vie), suspension, déblocage de la double
authentification, déconnexion. Il voit des chiffres d'usage, jamais le contenu : pas de devis, de facture,
de document ni de dictée. C'est la promesse faite aux clients (pages Confidentialité et Sous-traitance).
Chaque action est inscrite au journal.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import security
from app.db import get_db
from app.formules import FORMULES, LA_PLUS_COMPLETE
from app.models import Devis, Document, Entreprise, Facture, JournalAdmin, SessionAppareil, Utilisateur
from app.routers.auth import _ip

router = APIRouter(prefix="/admin", tags=["Administration"])

CodeFormule = Literal["decouverte", "solo", "pro", "equipe", "entreprise"]


# ---------- Schémas ----------

class Statistiques(BaseModel):
    entreprises: int
    utilisateurs: int
    entreprises_actives_30j: int  # au moins un devis créé ou modifié en 30 jours
    nouvelles_30j: int
    devis: int
    factures: int
    documents: int
    par_formule: dict[str, int]
    offertes: int
    suspendues: int
    revenu_mensuel_estime: float  # formules payantes non offertes, au prix mensuel, HT


class EntrepriseResume(BaseModel):
    id: uuid.UUID
    nom: str
    metier: str
    created_at: datetime
    formule: str
    formule_offerte: bool
    suspendue: bool
    utilisateurs: int
    devis: int
    factures: int
    documents: int
    derniere_activite: datetime | None


class UtilisateurAdmin(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    deux_facteurs: bool
    created_at: datetime
    derniere_connexion: datetime | None
    appareils_connectes: int


class EntrepriseDetail(EntrepriseResume):
    siret: str | None
    ville: str | None
    suspendue_le: datetime | None
    suspension_motif: str | None
    devis_30j: int
    utilisateurs_liste: list[UtilisateurAdmin]


class ChoixFormule(BaseModel):
    formule: CodeFormule
    offerte: bool = False


class Motif(BaseModel):
    motif: str = Field(min_length=3, max_length=300)


class LigneJournal(BaseModel):
    created_at: datetime
    admin_email: str
    action: str
    entreprise_id: uuid.UUID | None
    entreprise: str | None
    detail: str | None


# ---------- Outils ----------

def _tracer(db: Session, admin: Utilisateur, request: Request, action: str, e: Entreprise | None = None, detail: str = "") -> None:
    db.add(JournalAdmin(admin_email=admin.email, action=action, entreprise_id=e.id if e else None,
                        detail=detail[:500] or None, ip=_ip(request)[:45]))


def _compter(db: Session, modele, entreprise_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not entreprise_ids:
        return {}
    lignes = db.execute(select(modele.entreprise_id, func.count()).where(modele.entreprise_id.in_(entreprise_ids))
                        .group_by(modele.entreprise_id)).all()
    return dict(lignes)


def _resumes(db: Session, entreprises: list[Entreprise]) -> list[EntrepriseResume]:
    ids = [e.id for e in entreprises]
    users, devis, factures, docs = (_compter(db, m, ids) for m in (Utilisateur, Devis, Facture, Document))
    activite = dict(db.execute(select(Devis.entreprise_id, func.max(Devis.updated_at))
                               .where(Devis.entreprise_id.in_(ids)).group_by(Devis.entreprise_id)).all()) if ids else {}
    return [
        EntrepriseResume(
            id=e.id, nom=e.nom, metier=e.metier or "batiment", created_at=e.created_at, formule=e.formule or "decouverte",
            formule_offerte=bool(e.formule_offerte), suspendue=e.suspendue_le is not None,
            utilisateurs=users.get(e.id, 0), devis=devis.get(e.id, 0), factures=factures.get(e.id, 0),
            documents=docs.get(e.id, 0), derniere_activite=activite.get(e.id),
        )
        for e in entreprises
    ]


def _charger(db: Session, entreprise_id: uuid.UUID) -> Entreprise:
    e = db.get(Entreprise, entreprise_id)
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entreprise introuvable")
    return e


def _detail(db: Session, e: Entreprise) -> EntrepriseDetail:
    il_y_a_30j = datetime.now(timezone.utc) - timedelta(days=30)
    devis_30j = db.scalar(select(func.count()).select_from(Devis)
                          .where(Devis.entreprise_id == e.id, Devis.created_at >= il_y_a_30j)) or 0
    liste = []
    for u in sorted(e.utilisateurs, key=lambda u: (u.role != "patron", u.email)):
        actives = [s for s in u.sessions if not s.revoquee]
        liste.append(UtilisateurAdmin(
            id=u.id, email=u.email, role=u.role, deux_facteurs=u.totp_actif, created_at=u.created_at,
            derniere_connexion=max((s.derniere_activite for s in u.sessions), default=None),
            appareils_connectes=len(actives),
        ))
    return EntrepriseDetail(
        **_resumes(db, [e])[0].model_dump(), siret=e.siret, ville=e.ville, suspendue_le=e.suspendue_le,
        suspension_motif=e.suspension_motif, devis_30j=devis_30j, utilisateurs_liste=liste,
    )


# ---------- Routes ----------

@router.get("/statistiques", response_model=Statistiques)
def statistiques(admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    il_y_a_30j = datetime.now(timezone.utc) - timedelta(days=30)
    compte = lambda m, *w: db.scalar(select(func.count()).select_from(m).where(*w)) or 0  # noqa: E731
    par_formule = {code: 0 for code in FORMULES}
    revenu = 0.0
    for formule, offerte, suspendue, n in db.execute(
        select(Entreprise.formule, Entreprise.formule_offerte, Entreprise.suspendue_le.is_not(None), func.count())
        .group_by(Entreprise.formule, Entreprise.formule_offerte, Entreprise.suspendue_le.is_not(None))
    ).all():
        par_formule[formule or "decouverte"] = par_formule.get(formule or "decouverte", 0) + n
        if not offerte and not suspendue and formule in FORMULES:
            revenu += FORMULES[formule].prix_mensuel * n
    return Statistiques(
        entreprises=compte(Entreprise), utilisateurs=compte(Utilisateur),
        entreprises_actives_30j=db.scalar(select(func.count(func.distinct(Devis.entreprise_id))).where(Devis.updated_at >= il_y_a_30j)) or 0,
        nouvelles_30j=compte(Entreprise, Entreprise.created_at >= il_y_a_30j),
        devis=compte(Devis), factures=compte(Facture), documents=compte(Document), par_formule=par_formule,
        offertes=compte(Entreprise, Entreprise.formule_offerte.is_(True)),
        suspendues=compte(Entreprise, Entreprise.suspendue_le.is_not(None)), revenu_mensuel_estime=revenu,
    )


@router.get("/entreprises", response_model=list[EntrepriseResume])
def entreprises(q: str = "", admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    """Les 200 dernières inscrites, ou celles dont le nom ou une adresse e-mail contient `q`."""
    requete = select(Entreprise).order_by(Entreprise.created_at.desc()).limit(200)
    if q.strip():
        motif = f"%{q.strip().lower()[:100]}%"
        requete = requete.where(or_(
            func.lower(Entreprise.nom).like(motif),
            Entreprise.id.in_(select(Utilisateur.entreprise_id).where(func.lower(Utilisateur.email).like(motif))),
        ))
    return _resumes(db, list(db.scalars(requete).all()))


@router.get("/entreprises/{entreprise_id}", response_model=EntrepriseDetail)
def entreprise(entreprise_id: uuid.UUID, admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    return _detail(db, _charger(db, entreprise_id))


@router.put("/entreprises/{entreprise_id}/formule", response_model=EntrepriseDetail)
def changer_formule(entreprise_id: uuid.UUID, data: ChoixFormule, request: Request,
                    admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    e = _charger(db, entreprise_id)
    avant = f"{e.formule}{' (offerte)' if e.formule_offerte else ''}"
    e.formule, e.formule_offerte = data.formule, data.offerte
    _tracer(db, admin, request, "formule", e, f"{avant} → {data.formule}{' (offerte)' if data.offerte else ''}")
    db.commit()
    return _detail(db, e)


@router.post("/entreprises/{entreprise_id}/suspendre", response_model=EntrepriseDetail)
def suspendre(entreprise_id: uuid.UUID, data: Motif, request: Request,
              admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    e = _charger(db, entreprise_id)
    if admin.entreprise_id == e.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Vous ne pouvez pas suspendre votre propre entreprise.")
    e.suspendue_le, e.suspension_motif = datetime.now(timezone.utc), data.motif.strip()
    _tracer(db, admin, request, "suspension", e, data.motif)
    db.commit()
    return _detail(db, e)


@router.post("/entreprises/{entreprise_id}/reactiver", response_model=EntrepriseDetail)
def reactiver(entreprise_id: uuid.UUID, request: Request,
              admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    e = _charger(db, entreprise_id)
    e.suspendue_le = e.suspension_motif = None
    _tracer(db, admin, request, "reactivation", e)
    db.commit()
    return _detail(db, e)


def _utilisateur(db: Session, utilisateur_id: uuid.UUID) -> Utilisateur:
    u = db.get(Utilisateur, utilisateur_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    return u


@router.post("/utilisateurs/{utilisateur_id}/deconnecter", response_model=EntrepriseDetail)
def deconnecter(utilisateur_id: uuid.UUID, request: Request,
                admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    """Déconnecte tous les appareils de la personne (téléphone perdu, compte compromis)."""
    u = _utilisateur(db, utilisateur_id)
    for s in u.sessions:
        s.revoquee = True
    _tracer(db, admin, request, "deconnexion", u.entreprise, u.email)
    db.commit()
    return _detail(db, u.entreprise)


@router.post("/utilisateurs/{utilisateur_id}/retirer-2fa", response_model=EntrepriseDetail)
def retirer_2fa(utilisateur_id: uuid.UUID, data: Motif, request: Request,
                admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    """Pour une personne bloquée (téléphone perdu) dont vous avez vérifié l'identité : la double authentification
    est retirée et tous ses appareils déconnectés ; elle se reconnecte avec son mot de passe et la réactive."""
    u = _utilisateur(db, utilisateur_id)
    if u.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Pas sur votre propre compte : l'administration exige la double authentification.")
    u.totp_actif, u.totp_secret, u.methode_2fa, u.email_2fa = False, None, None, None
    for s in u.sessions:
        s.revoquee = True
    _tracer(db, admin, request, "retrait_2fa", u.entreprise, f"{u.email} : {data.motif}")
    db.commit()
    return _detail(db, u.entreprise)


@router.get("/journal", response_model=list[LigneJournal])
def journal(admin: Utilisateur = Depends(security.exiger_admin), db: Session = Depends(get_db)):
    lignes = db.scalars(select(JournalAdmin).order_by(JournalAdmin.created_at.desc()).limit(200)).all()
    noms = dict(db.execute(select(Entreprise.id, Entreprise.nom)
                           .where(Entreprise.id.in_({l.entreprise_id for l in lignes if l.entreprise_id}))).all())
    return [LigneJournal(created_at=l.created_at, admin_email=l.admin_email, action=l.action, entreprise_id=l.entreprise_id,
                         entreprise=noms.get(l.entreprise_id), detail=l.detail) for l in lignes]


def offrir_aux_admins(db: Session) -> None:
    """Au démarrage : l'entreprise de chaque administrateur a la formule la plus complète (Entreprise,
    utilisateurs illimités), offerte à vie."""
    emails = security.emails_admin()
    if not emails:
        return
    for u in db.scalars(select(Utilisateur).where(func.lower(Utilisateur.email).in_(emails),
                                                  Utilisateur.email_verifie_le.is_not(None))).all():
        e = u.entreprise
        if e.formule != LA_PLUS_COMPLETE or not e.formule_offerte or e.suspendue_le:
            e.formule, e.formule_offerte, e.suspendue_le, e.suspension_motif = LA_PLUS_COMPLETE, True, None, None
            db.add(JournalAdmin(admin_email=u.email, action="formule", entreprise_id=e.id,
                                detail=f"Accès administrateur : {FORMULES[LA_PLUS_COMPLETE].nom} offerte à vie"))
    db.commit()
