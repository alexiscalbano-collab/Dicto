"""Acceptation du devis en ligne par le client, sans compte : il reçoit un lien secret, lit le devis et l'accepte.

- Le lien (/accepter#jeton=…) n'est connu que du client : seule son empreinte est gardée.
- Il expire avec la validité du devis et tombe si le devis est modifié.
- L'acceptation enregistre le nom saisi, la date, l'adresse IP et le navigateur (signature électronique simple),
  passe le devis en « accepté » et prévient l'entreprise par e-mail. Un devis accepté ne se modifie plus.
"""
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import security
from app.config import settings
from app.db import get_db
from app.metiers import profil
from app.models import Devis, Utilisateur
from app.routers.auth import _appareil, _ip
from app.routers.entreprise import valeur
from app.routers.mes_devis import (
    COMPTES_DANS_LE_TOTAL, DetailTva, _charger, _nom_fichier, _pdf, detail, problemes, taux_ligne, total_ligne, totaux,
)
from app.security import utilisateur_courant
from app.services import email as email_service
from app.services.pdf_devis import denomination

router = APIRouter(tags=["Acceptation en ligne"])


class JetonDevis(BaseModel):
    jeton: str = Field(max_length=200)


class Accord(JetonDevis):
    nom: str = Field(min_length=2, max_length=120)
    accepte: bool = False  # case « J'accepte ce devis » : obligatoire


class Refus(JetonDevis):
    motif: str = Field(default="", max_length=500)


class LignePublique(BaseModel):
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    total_ht: float
    taux_tva: float


class DevisPublic(BaseModel):
    numero: str
    titre: str
    entreprise: str
    client: str
    adresse: str
    delai: str
    lignes: list[LignePublique]
    total_ht: float
    total_tva: float
    total_ttc: float
    detail_tva: list[DetailTva]
    franchise_tva: bool
    conditions_paiement: str
    valable_jusqu_au: datetime
    mention_accord: str
    clients_particuliers: bool
    statut: str
    signe_le: datetime | None
    signe_par: str | None


class LienAcceptation(BaseModel):
    url: str
    expire_le: datetime


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def creer_lien(d: Devis) -> LienAcceptation:
    """Nouveau lien (l'ancien ne marche plus). À appeler avant db.commit()."""
    secret = secrets.token_urlsafe(32)
    d.lien_empreinte = security.empreinte("acceptation", d.id, secret)
    d.lien_expire_le = datetime.now(timezone.utc) + timedelta(days=int(valeur(d.entreprise, "validite_jours") or 30))
    return LienAcceptation(url=f"{settings.frontend_url}/accepter#jeton={d.id}.{secret}", expire_le=d.lien_expire_le)


def _lire(db: Session, jeton: str, request: Request) -> Devis:
    cle = f"acceptation-ip:{_ip(request)}"
    security.limiteur.verifier(cle)
    try:
        id_devis, secret = jeton.split(".", 1)
        d = db.get(Devis, uuid.UUID(id_devis))
    except ValueError:
        d = None
    valable = (
        d is not None and d.lien_empreinte and d.lien_expire_le
        and hmac.compare_digest(d.lien_empreinte, security.empreinte("acceptation", d.id, secret))
    )
    if not valable:
        security.limiteur.echec(cle)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce lien n'est pas valable. Demandez à l'entreprise de vous renvoyer le devis.")
    if not d.signe_le and _utc(d.lien_expire_le) < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_410_GONE, "Ce devis n'est plus valable. Demandez-en un nouveau à l'entreprise.")
    return d


def _public(d: Devis) -> DevisPublic:
    e = d.entreprise
    t = totaux(d)
    return DevisPublic(
        numero=d.numero, titre=d.titre, entreprise=denomination(e.nom, e.forme_juridique), client=d.client_nom,
        adresse=d.client_adresse, delai=d.delai or "",
        lignes=[
            LignePublique(libelle=l.libelle, quantite=l.quantite, unite=l.unite, prix_unitaire=l.prix_unitaire_centimes / 100,
                          total_ht=total_ligne(l) / 100, taux_tva=taux_ligne(d, l))
            for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL
        ],
        total_ht=t.total_ht, total_tva=t.total_tva, total_ttc=t.total_ttc, detail_tva=t.detail_tva,
        franchise_tva=bool(e.franchise_tva), conditions_paiement=valeur(e, "conditions_paiement"),
        valable_jusqu_au=d.lien_expire_le, mention_accord=profil(valeur(e, "metier")).mention_accord,
        clients_particuliers=bool(valeur(e, "clients_particuliers")),
        statut="accepte" if d.signe_le else ("refuse" if d.refuse_le else "en_attente"),
        signe_le=d.signe_le, signe_par=d.signe_par,
    )


def _prevenir(d: Devis, sujet: str, texte: str) -> None:
    """Prévient l'entreprise ; un échec d'e-mail n'annule pas la réponse du client."""
    destinataire = d.entreprise.email_contact or next((u.email for u in d.entreprise.utilisateurs if u.role == "patron"), None)
    if not destinataire:
        return
    try:
        email_service.envoyer(destinataire, sujet, texte)
    except email_service.EnvoiImpossible:
        pass


# ---------- Côté entreprise ----------

@router.post("/devis/{devis_id:uuid}/lien", response_model=LienAcceptation)
def lien(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Lien d'acceptation à copier (SMS, messagerie). Il remplace le précédent."""
    d = _charger(db, devis_id, user)
    if d.signe_le:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis est déjà accepté.")
    manque = problemes(d)
    if manque:
        raise HTTPException(status.HTTP_409_CONFLICT, "À compléter avant d'envoyer le lien : " + " ; ".join(manque))
    nouveau = creer_lien(d)
    if d.statut == "brouillon":
        d.statut = "envoye"
    db.commit()
    return nouveau


# ---------- Côté client (sans compte) ----------

@router.post("/public/devis", response_model=DevisPublic)
def consulter(data: JetonDevis, request: Request, db: Session = Depends(get_db)):
    return _public(_lire(db, data.jeton, request))


@router.post("/public/devis/pdf")
def pdf(data: JetonDevis, request: Request, db: Session = Depends(get_db)):
    d = _lire(db, data.jeton, request)
    return Response(
        _pdf(d), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{_nom_fichier(d)}"', "Cache-Control": "private, no-store"},
    )


@router.post("/public/devis/accepter", response_model=DevisPublic)
def accepter(data: Accord, request: Request, db: Session = Depends(get_db)):
    d = _lire(db, data.jeton, request)
    if d.signe_le:
        return _public(d)  # déjà accepté : rien ne change
    if not data.accepte:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cochez la case pour accepter le devis.")
    maintenant = datetime.now(timezone.utc)
    d.signe_le, d.signe_par = maintenant, " ".join(data.nom.split())
    d.signe_ip, d.signe_appareil = _ip(request)[:64], (_appareil(request) or "")[:300]
    d.refuse_le, d.refus_motif, d.statut, d.updated_at = None, None, "accepte", maintenant
    db.commit()
    _prevenir(d, f"Devis {d.numero} accepté par {d.signe_par}",
              f"Bonne nouvelle : {d.signe_par} a accepté en ligne le devis {d.numero} ({d.titre}) "
              f"le {maintenant.strftime('%d/%m/%Y à %H:%M')} (UTC).\n\nLe PDF du devis porte maintenant la mention "
              "de l'acceptation. Vous pouvez préparer la facture d'acompte depuis Dicto.\n\nL'équipe Dicto")
    return _public(d)


@router.post("/public/devis/refuser", response_model=DevisPublic)
def refuser(data: Refus, request: Request, db: Session = Depends(get_db)):
    d = _lire(db, data.jeton, request)
    if d.signe_le:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis est déjà accepté.")
    if d.refuse_le:
        return _public(d)  # déjà refusé : l'entreprise a déjà été prévenue, pas un e-mail par clic
    d.refuse_le, d.refus_motif, d.statut = datetime.now(timezone.utc), data.motif.strip() or None, "refuse"
    db.commit()
    _prevenir(d, f"Devis {d.numero} refusé", f"Le client a refusé en ligne le devis {d.numero} ({d.titre})."
              + (f"\n\nSon message : {d.refus_motif}" if d.refus_motif else "") + "\n\nL'équipe Dicto")
    return _public(d)
