"""Factures : émises à partir d'un devis prêt, puis figées.

Une facture émise ne se modifie ni ne se supprime (numérotation continue, conservation 10 ans) :
tout ce qu'elle affiche est copié au moment de l'émission. Seuls changent ensuite le paiement et l'envoi.
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Devis, Entreprise, Facture, Utilisateur
from app.routers.entreprise import valeur
from app.routers.mes_devis import (
    COMPTES_DANS_LE_TOTAL, DetailTva, detail_tva, envois, problemes, taux_applique, taux_ligne, total_ligne, totaux,
)
from app.security import utilisateur_courant, verifier_appartenance
from app.services import email, pdf_facture, stockage

router = APIRouter(prefix="/factures", tags=["Factures"])

CHAMPS_EMETTEUR = (
    "nom", "forme_juridique", "capital", "adresse", "code_postal", "ville", "telephone", "email_contact", "siret",
    "immatriculation", "tva_intracom", "franchise_tva", "assurance_nom", "assurance_coordonnees", "assurance_contrat",
    "assurance_zone", "metier", "clients_particuliers",
)


# ---------- Schémas ----------

class Emission(BaseModel):
    date_execution: date | None = None  # fin des travaux ; aujourd'hui par défaut
    client_siren: str = Field(default="", max_length=20)  # client professionnel : obligatoire sur ses factures

    @field_validator("client_siren")
    @classmethod
    def _siren(cls, v: str) -> str:
        v = "".join(v.split())
        if v and not (v.isdigit() and len(v) in (9, 14)):
            raise ValueError("SIREN : 9 chiffres (ou SIRET : 14 chiffres)")
        return v


class Paiement(BaseModel):
    payee: bool = True
    date_paiement: date | None = None


class Envoi(BaseModel):
    email: EmailStr
    message: str = Field(default="", max_length=3000)
    copie: bool = True


class LigneFacture(BaseModel):
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    total_ht: float
    taux_tva: float


class FactureResume(BaseModel):
    id: str
    numero: str
    statut: Literal["emise", "payee", "en_retard"]
    titre: str
    client: str
    total_ttc: float
    date_emission: date
    date_echeance: date
    date_paiement: date | None


class FactureDetail(FactureResume):
    devis_id: str | None
    devis_numero: str
    date_execution: date
    adresse: str
    client_email: str | None
    client_siren: str | None
    taux_tva: float
    mention_exoneration: str
    franchise_tva: bool
    lignes: list[LigneFacture]
    total_ht: float
    total_tva: float
    detail_tva: list[DetailTva]
    envoye_le: datetime | None
    envoye_a: str | None


# ---------- Conversion ----------

def statut(f: Facture) -> str:
    if f.statut == "payee":
        return "payee"
    return "en_retard" if f.date_echeance < date.today() else "emise"


def resume(f: Facture) -> FactureResume:
    return FactureResume(
        id=str(f.id), numero=f.numero, statut=statut(f), titre=f.titre, client=f.client_nom,
        total_ttc=f.total_ttc_centimes / 100, date_emission=f.date_emission, date_echeance=f.date_echeance,
        date_paiement=f.date_paiement,
    )


def taux_de(f: Facture, ligne: dict) -> float:
    """Taux d'une ligne figée (les factures d'avant la TVA par ligne n'en ont pas : taux de la facture)."""
    return ligne.get("taux_tva", f.taux_tva)


def detail_de(f: Facture) -> list[DetailTva]:
    return detail_tva([(taux_de(f, l), l["total_centimes"]) for l in f.lignes], f.taux_tva)[0]


def detail(f: Facture) -> FactureDetail:
    return FactureDetail(
        **resume(f).model_dump(), devis_id=str(f.devis_id) if f.devis_id else None, devis_numero=f.devis_numero,
        date_execution=f.date_execution, adresse=f.client_adresse, client_email=f.client_email,
        client_siren=f.client_siren, taux_tva=f.taux_tva, mention_exoneration=f.mention_exoneration or "",
        franchise_tva=bool(f.emetteur.get("franchise_tva")),
        lignes=[
            LigneFacture(libelle=l["libelle"], quantite=l["quantite"], unite=l["unite"], taux_tva=taux_de(f, l),
                         prix_unitaire=l["prix_unitaire_centimes"] / 100, total_ht=l["total_centimes"] / 100)
            for l in f.lignes
        ],
        total_ht=f.total_ht_centimes / 100, total_tva=f.total_tva_centimes / 100, detail_tva=detail_de(f),
        envoye_le=f.envoye_le, envoye_a=f.envoye_a,
    )


def _prochain_numero(db: Session, entreprise_id: uuid.UUID, annee: int) -> str:
    prefixe = f"F-{annee}-"
    numeros = db.scalars(
        select(Facture.numero).where(Facture.entreprise_id == entreprise_id, Facture.numero.like(f"{prefixe}%"))
    ).all()
    suivant = max((int(n.removeprefix(prefixe)) for n in numeros if n.removeprefix(prefixe).isdigit()), default=0) + 1
    return f"{prefixe}{suivant:04d}"


def _charger(db: Session, facture_id: uuid.UUID, user: Utilisateur) -> Facture:
    f = db.get(Facture, facture_id)
    verifier_appartenance(f, user)
    return f


def _figer(d: Devis, data: Emission, aujourd_hui: date) -> dict:
    """Tout ce que la facture affichera, copié du devis et de l'entreprise à l'instant de l'émission."""
    e: Entreprise = d.entreprise
    t = totaux(d)
    lignes = [
        {"libelle": l.libelle, "quantite": l.quantite, "unite": l.unite, "taux_tva": taux_ligne(d, l),
         "prix_unitaire_centimes": l.prix_unitaire_centimes, "total_centimes": total_ligne(l)}
        for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL
    ]
    delai = int(valeur(e, "delai_paiement_jours"))
    emetteur = {
        c: valeur(e, c) if c in ("franchise_tva", "assurance_zone", "metier", "clients_particuliers") else getattr(e, c)
        for c in CHAMPS_EMETTEUR
    }
    return dict(
        devis_id=d.id, devis_numero=d.numero, statut="emise", date_emission=aujourd_hui,
        date_execution=data.date_execution or aujourd_hui, date_echeance=aujourd_hui + timedelta(days=delai),
        titre=d.titre, client_nom=d.client_nom, client_adresse=d.client_adresse, client_email=d.client_email,
        client_siren=data.client_siren or None, taux_tva=taux_applique(d), lignes=lignes,
        mention_exoneration=d.mention_exoneration,
        total_ht_centimes=round(t.total_ht * 100), total_tva_centimes=round(t.total_tva * 100),
        total_ttc_centimes=round(t.total_ttc * 100), emetteur=emetteur,
    )


# ---------- Routes ----------

@router.post("/depuis-devis/{devis_id:uuid}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def emettre(devis_id: uuid.UUID, data: Emission, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Émet la facture d'un devis. Refusé si le devis n'est pas complet ou a déjà sa facture."""
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    if db.scalar(select(Facture.id).where(Facture.devis_id == d.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a déjà sa facture.")
    manque = problemes(d)
    if manque:
        raise HTTPException(status.HTTP_409_CONFLICT, "À compléter avant la facture : " + " ; ".join(manque))
    aujourd_hui = date.today()
    if data.date_execution and data.date_execution > aujourd_hui:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La date de fin des travaux ne peut pas être dans le futur.")
    for _ in range(3):  # deux émissions simultanées peuvent viser le même numéro
        f = Facture(entreprise_id=user.entreprise_id, numero=_prochain_numero(db, user.entreprise_id, aujourd_hui.year),
                    **_figer(d, data, aujourd_hui))
        db.add(f)
        if d.statut in ("brouillon", "envoye"):
            d.statut = "accepte"  # facturer un devis, c'est qu'il a été accepté
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.scalar(select(Facture.id).where(Facture.devis_id == d.id)):
                raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a déjà sa facture.")
            continue
        db.refresh(f)
        return detail(f)
    raise HTTPException(status.HTTP_409_CONFLICT, "Réessayez dans un instant.")


@router.get("", response_model=list[FactureResume])
def lister(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    requete = select(Facture).where(Facture.entreprise_id == user.entreprise_id).order_by(Facture.numero.desc())
    return [resume(f) for f in db.scalars(requete)]


@router.get("/de-devis/{devis_id:uuid}", response_model=FactureResume | None)
def facture_du_devis(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    f = db.scalar(select(Facture).where(Facture.devis_id == d.id))
    return resume(f) if f else None


@router.get("/{facture_id:uuid}", response_model=FactureDetail)
def lire(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return detail(_charger(db, facture_id, user))


@router.post("/{facture_id:uuid}/paiement", response_model=FactureDetail)
def paiement(facture_id: uuid.UUID, data: Paiement, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Marque la facture payée (date du jour par défaut) ou annule ce marquage."""
    f = _charger(db, facture_id, user)
    if data.payee:
        jour = data.date_paiement or date.today()
        if jour > date.today() or jour < f.date_emission:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Date de paiement entre l'émission et aujourd'hui.")
        f.statut, f.date_paiement = "payee", jour
    else:
        f.statut, f.date_paiement = "emise", None
    db.commit()
    return detail(f)


def _pdf(f: Facture) -> bytes:
    e = f.entreprise
    logo = None
    if e.logo and stockage.chemin_absolu(e.logo).exists():
        logo = stockage.chemin_absolu(e.logo).read_bytes()
    return pdf_facture.generer(f, logo, [(t.taux, t.base_ht, t.tva) for t in detail_de(f)])


@router.get("/{facture_id:uuid}/pdf")
def pdf(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = _charger(db, facture_id, user)
    return Response(
        _pdf(f), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Facture-{f.numero}.pdf"', "Cache-Control": "private, no-store"},
    )


@router.post("/{facture_id:uuid}/envoyer", response_model=FactureDetail)
def envoyer(facture_id: uuid.UUID, data: Envoi, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = _charger(db, facture_id, user)
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)
    e = f.entreprise
    nom = " ".join(e.nom.split())
    corps = data.message.strip() or (
        f"Bonjour,\n\nVeuillez trouver ci-jointe notre facture {f.numero} pour : {f.titre}.\n"
        f"Montant : {pdf_facture.montant(f.total_ttc_centimes / 100).replace(chr(160), ' ')} TTC, "
        f"à régler avant le {f.date_echeance.strftime('%d/%m/%Y')}.\n\nCordialement,\n{nom}"
    )
    piece = (f"Facture-{f.numero}.pdf", _pdf(f), "application/pdf")
    try:
        email.envoyer(str(data.email), f"Facture {f.numero} – {nom}", corps, pieces_jointes=[piece],
                      repondre_a=e.email_contact or user.email)
    except email.EnvoiImpossible as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(err))
    if data.copie and user.email.lower() != str(data.email).lower():
        try:
            email.envoyer(user.email, f"[Copie] Facture {f.numero} envoyée à {data.email}", corps, pieces_jointes=[piece])
        except email.EnvoiImpossible:
            pass
    envois.echec(cle)
    f.envoye_le, f.envoye_a = datetime.now(timezone.utc), str(data.email)
    db.commit()
    return detail(f)
