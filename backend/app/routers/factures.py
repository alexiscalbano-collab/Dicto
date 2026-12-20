"""Factures : émises à partir d'un devis prêt, puis figées.

Une facture émise ne se modifie ni ne se supprime (numérotation continue, conservation 10 ans) :
tout ce qu'elle affiche est copié au moment de l'émission. Seuls changent ensuite le paiement et l'envoi.

- Acompte : un pourcentage du devis, ventilé par taux de TVA ; plusieurs possibles, 99 % au total au plus.
- Facture : toutes les lignes du devis, moins les acomptes déjà facturés → « reste à payer ».
- Avoir : annule entièrement une facture ou un acompte ; le devis peut ensuite être refacturé.
"""
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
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
from app.services import email, facturx, pdf_facture, relances, stockage

router = APIRouter(prefix="/factures", tags=["Factures"])

log = logging.getLogger("dicto.factures")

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


class Acompte(BaseModel):
    pourcentage: float = Field(gt=0, lt=100)


class DemandeAvoir(BaseModel):
    motif: str = Field(min_length=3, max_length=300)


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


class AcompteDeduit(BaseModel):
    numero: str
    date: date
    ttc: float


class FactureResume(BaseModel):
    id: str
    numero: str
    type: Literal["facture", "acompte", "avoir"]
    statut: Literal["emise", "payee", "en_retard", "annulee", "avoir"]
    titre: str
    client: str
    total_ttc: float
    a_payer: float  # reste à payer (facture : moins les acomptes ; avoir : 0)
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
    relances: int  # relances de paiement envoyées au client
    relance_le: datetime | None
    pourcentage: float | None
    motif: str | None
    origine: dict | None  # avoir : {"id", "numero"} de la facture annulée
    annulee_par: dict | None  # facture annulée : {"id", "numero"} de l'avoir
    acomptes_deduits: list[AcompteDeduit]


# ---------- Conversion ----------

def avoir_de(db: Session, f: Facture) -> Facture | None:
    return db.scalar(select(Facture).where(Facture.facture_origine_id == f.id, Facture.type == "avoir"))


def statut(f: Facture, annulee: bool = False) -> str:
    if f.type == "avoir":
        return "avoir"
    if annulee:
        return "annulee"
    if f.statut == "payee":
        return "payee"
    return "en_retard" if f.date_echeance < date.today() else "emise"


def a_payer(f: Facture) -> int:
    if f.type == "avoir":
        return 0
    return f.total_ttc_centimes if f.reste_a_payer_centimes is None else f.reste_a_payer_centimes


def resume(f: Facture, db: Session) -> FactureResume:
    annulee = f.type != "avoir" and avoir_de(db, f) is not None
    return FactureResume(
        id=str(f.id), numero=f.numero, type=f.type or "facture", statut=statut(f, annulee), titre=f.titre,
        client=f.client_nom, total_ttc=f.total_ttc_centimes / 100, a_payer=0 if annulee else a_payer(f) / 100,
        date_emission=f.date_emission, date_echeance=f.date_echeance, date_paiement=f.date_paiement,
    )


def taux_de(f: Facture, ligne: dict) -> float:
    """Taux d'une ligne figée (les factures d'avant la TVA par ligne n'en ont pas : taux de la facture)."""
    return ligne.get("taux_tva", f.taux_tva)


def detail_de(f: Facture) -> list[DetailTva]:
    return detail_tva([(taux_de(f, l), l["total_centimes"]) for l in f.lignes], f.taux_tva)[0]


def detail(f: Facture, db: Session) -> FactureDetail:
    origine = db.get(Facture, f.facture_origine_id) if f.facture_origine_id else None
    avoir = avoir_de(db, f) if f.type != "avoir" else None
    return FactureDetail(
        **resume(f, db).model_dump(), devis_id=str(f.devis_id) if f.devis_id else None, devis_numero=f.devis_numero,
        pourcentage=f.pourcentage, motif=f.motif,
        origine={"id": str(origine.id), "numero": origine.numero} if origine else None,
        annulee_par={"id": str(avoir.id), "numero": avoir.numero} if avoir else None,
        acomptes_deduits=[
            AcompteDeduit(numero=a["numero"], date=a["date"], ttc=a["ttc_centimes"] / 100) for a in (f.acomptes_deduits or [])
        ],
        date_execution=f.date_execution, adresse=f.client_adresse, client_email=f.client_email,
        client_siren=f.client_siren, taux_tva=f.taux_tva, mention_exoneration=f.mention_exoneration or "",
        franchise_tva=bool(f.emetteur.get("franchise_tva")),
        lignes=[
            LigneFacture(libelle=l["libelle"], quantite=l["quantite"], unite=l["unite"], taux_tva=taux_de(f, l),
                         prix_unitaire=l["prix_unitaire_centimes"] / 100, total_ht=l["total_centimes"] / 100)
            for l in f.lignes
        ],
        total_ht=f.total_ht_centimes / 100, total_tva=f.total_tva_centimes / 100, detail_tva=detail_de(f),
        relances=f.relances or 0, relance_le=f.relance_le, envoye_le=f.envoye_le, envoye_a=f.envoye_a,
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


def _emetteur(e: Entreprise) -> dict:
    return {
        c: valeur(e, c) if c in ("franchise_tva", "assurance_zone", "metier", "clients_particuliers") else getattr(e, c)
        for c in CHAMPS_EMETTEUR
    }


def _totaux_lignes(lignes: list[dict], taux_defaut: float) -> dict:
    ht = sum(l["total_centimes"] for l in lignes)
    _, tva = detail_tva([(l["taux_tva"], l["total_centimes"]) for l in lignes], taux_defaut)
    return dict(total_ht_centimes=ht, total_tva_centimes=tva, total_ttc_centimes=ht + tva)


def _acomptes_valables(db: Session, d: Devis) -> list[Facture]:
    """Acomptes du devis qui n'ont pas été annulés par un avoir."""
    return [
        a for a in db.scalars(select(Facture).where(Facture.devis_id == d.id, Facture.type == "acompte").order_by(Facture.numero))
        if avoir_de(db, a) is None
    ]


def _facture_valable(db: Session, d: Devis) -> Facture | None:
    """La facture (de solde) du devis, si elle n'a pas été annulée."""
    for f in db.scalars(select(Facture).where(Facture.devis_id == d.id, Facture.type == "facture")):
        if avoir_de(db, f) is None:
            return f
    return None


def _base(d: Devis, data: Emission, aujourd_hui: date) -> dict:
    """Ce que toute facture du devis copie : client, entreprise, dates."""
    e: Entreprise = d.entreprise
    return dict(
        devis_id=d.id, devis_numero=d.numero, statut="emise", date_emission=aujourd_hui,
        date_execution=data.date_execution or aujourd_hui,
        date_echeance=aujourd_hui + timedelta(days=int(valeur(e, "delai_paiement_jours"))),
        titre=d.titre, client_nom=d.client_nom, client_adresse=d.client_adresse, client_email=d.client_email,
        client_siren=data.client_siren or None, taux_tva=taux_applique(d),
        mention_exoneration=d.mention_exoneration, emetteur=_emetteur(e),
    )


def _figer(d: Devis, data: Emission, aujourd_hui: date, acomptes: list[Facture]) -> dict:
    """Facture du devis : toutes les lignes comptées, moins les acomptes déjà facturés."""
    lignes = [
        {"libelle": l.libelle, "quantite": l.quantite, "unite": l.unite, "taux_tva": taux_ligne(d, l),
         "prix_unitaire_centimes": l.prix_unitaire_centimes, "total_centimes": total_ligne(l)}
        for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL
    ]
    montants = _totaux_lignes(lignes, taux_applique(d))
    deduits = [{"numero": a.numero, "date": a.date_emission.isoformat(), "ttc_centimes": a.total_ttc_centimes} for a in acomptes]
    reste = montants["total_ttc_centimes"] - sum(a["ttc_centimes"] for a in deduits)
    return dict(**_base(d, data, aujourd_hui), type="facture", lignes=lignes, **montants,
                acomptes_deduits=deduits or None, reste_a_payer_centimes=reste if deduits else None)


def _figer_acompte(d: Devis, pourcentage: float, aujourd_hui: date) -> dict:
    """Acompte : une ligne par taux de TVA du devis, au prorata."""
    t = totaux(d)
    part = Decimal(str(pourcentage)) / 100
    lignes = []
    for x in t.detail_tva:
        if x.base_ht == 0:
            continue
        ht = int((Decimal(str(x.base_ht)) * 100 * part).quantize(Decimal("1"), ROUND_HALF_UP))
        libelle = f"Acompte de {pourcentage:g} % sur le devis n° {d.numero}"
        if len(t.detail_tva) > 1:
            libelle += f" (part à {x.taux:g} % de TVA)"
        lignes.append({"libelle": libelle.replace(".", ","), "quantite": 1, "unite": "forfait", "taux_tva": x.taux,
                       "prix_unitaire_centimes": ht, "total_centimes": ht})
    base = _base(d, Emission(), aujourd_hui)
    base["date_execution"] = aujourd_hui
    return dict(**base, type="acompte", pourcentage=pourcentage, lignes=lignes, **_totaux_lignes(lignes, taux_applique(d)))


def _inserer(db: Session, entreprise_id: uuid.UUID, champs: dict) -> Facture:
    """Attribue le numéro suivant et enregistre (en réessayant si deux émissions visent le même numéro)."""
    for _ in range(3):
        f = Facture(entreprise_id=entreprise_id, numero=_prochain_numero(db, entreprise_id, champs["date_emission"].year), **champs)
        db.add(f)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(f)
        return f
    raise HTTPException(status.HTTP_409_CONFLICT, "Réessayez dans un instant.")


# ---------- Routes ----------

def _devis_pret(db: Session, devis_id: uuid.UUID, user: Utilisateur, quoi: str) -> Devis:
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    manque = problemes(d)
    if manque:
        raise HTTPException(status.HTTP_409_CONFLICT, f"À compléter avant {quoi} : " + " ; ".join(manque))
    return d


@router.post("/depuis-devis/{devis_id:uuid}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def emettre(devis_id: uuid.UUID, data: Emission, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Émet la facture d'un devis (moins ses acomptes). Refusé si le devis n'est pas complet ou a déjà sa facture."""
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    if _facture_valable(db, d):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a déjà sa facture.")
    d = _devis_pret(db, devis_id, user, "la facture")
    aujourd_hui = date.today()
    if data.date_execution and data.date_execution > aujourd_hui:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La date de fin des travaux ne peut pas être dans le futur.")
    acomptes = _acomptes_valables(db, d)
    champs = _figer(d, data, aujourd_hui, acomptes)
    if acomptes and champs["reste_a_payer_centimes"] < 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Les acomptes dépassent le montant du devis : annulez-en un par un avoir.")
    if d.statut in ("brouillon", "envoye"):
        d.statut = "accepte"  # facturer un devis, c'est qu'il a été accepté
    return detail(_inserer(db, user.entreprise_id, champs), db)


@router.post("/acompte/{devis_id:uuid}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def acompte(devis_id: uuid.UUID, data: Acompte, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Facture d'acompte : un pourcentage du devis. Plusieurs possibles, 99 % au total au plus, avant la facture."""
    d = _devis_pret(db, devis_id, user, "l'acompte")
    if _facture_valable(db, d):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis est déjà facturé : plus d'acompte possible.")
    deja = sum(a.pourcentage or 0 for a in _acomptes_valables(db, d))
    if deja + data.pourcentage >= 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Acomptes déjà facturés : {deja:g} %. Le total doit rester sous 100 %.")
    if d.statut in ("brouillon", "envoye"):
        d.statut = "accepte"
    return detail(_inserer(db, user.entreprise_id, _figer_acompte(d, round(data.pourcentage, 2), date.today())), db)


@router.post("/{facture_id:uuid}/avoir", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def avoir(facture_id: uuid.UUID, data: DemandeAvoir, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Avoir d'annulation : reprend la facture (ou l'acompte) en négatif. La facture d'origine reste, marquée annulée."""
    f = _charger(db, facture_id, user)
    if f.type == "avoir":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Un avoir ne s'annule pas.")
    if avoir_de(db, f):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette facture est déjà annulée.")
    if f.type == "acompte" and f.devis_id:
        solde = db.scalar(select(Facture).where(Facture.devis_id == f.devis_id, Facture.type == "facture"))
        if solde and avoir_de(db, solde) is None and any(a["numero"] == f.numero for a in (solde.acomptes_deduits or [])):
            raise HTTPException(status.HTTP_409_CONFLICT, f"Cet acompte est déduit de la facture {solde.numero} : annulez-la d'abord.")
    lignes = [{**l, "prix_unitaire_centimes": -l["prix_unitaire_centimes"], "total_centimes": -l["total_centimes"]} for l in f.lignes]
    aujourd_hui = date.today()
    champs = dict(
        devis_id=f.devis_id, devis_numero=f.devis_numero, type="avoir", facture_origine_id=f.id, motif=data.motif.strip(),
        statut="emise", date_emission=aujourd_hui, date_execution=f.date_execution, date_echeance=aujourd_hui,
        titre=f.titre, client_nom=f.client_nom, client_adresse=f.client_adresse, client_email=f.client_email,
        client_siren=f.client_siren, taux_tva=f.taux_tva, mention_exoneration=f.mention_exoneration,
        emetteur=f.emetteur, lignes=lignes, total_ht_centimes=-f.total_ht_centimes,
        total_tva_centimes=-f.total_tva_centimes, total_ttc_centimes=-f.total_ttc_centimes,
    )
    return detail(_inserer(db, user.entreprise_id, champs), db)


@router.get("", response_model=list[FactureResume])
def lister(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    requete = select(Facture).where(Facture.entreprise_id == user.entreprise_id).order_by(Facture.numero.desc())
    return [resume(f, db) for f in db.scalars(requete)]


class FacturesDuDevis(BaseModel):
    factures: list[FactureResume]  # acomptes, facture et avoirs, dans l'ordre d'émission
    facture_possible: bool  # pas encore de facture valable
    acompte_possible: bool
    acomptes_pourcentage: float  # déjà facturés (hors acomptes annulés)


@router.get("/de-devis/{devis_id:uuid}", response_model=FacturesDuDevis)
def factures_du_devis(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    toutes = db.scalars(select(Facture).where(Facture.devis_id == d.id).order_by(Facture.numero)).all()
    deja = sum(a.pourcentage or 0 for a in _acomptes_valables(db, d))
    libre = _facture_valable(db, d) is None
    return FacturesDuDevis(
        factures=[resume(f, db) for f in toutes], facture_possible=libre,
        acompte_possible=libre and deja < 99, acomptes_pourcentage=deja,
    )


@router.get("/{facture_id:uuid}", response_model=FactureDetail)
def lire(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return detail(_charger(db, facture_id, user), db)


@router.post("/{facture_id:uuid}/paiement", response_model=FactureDetail)
def paiement(facture_id: uuid.UUID, data: Paiement, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Marque la facture payée (date du jour par défaut) ou annule ce marquage."""
    f = _charger(db, facture_id, user)
    if f.type == "avoir" or avoir_de(db, f):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Un avoir ou une facture annulée ne se paie pas.")
    if data.payee:
        jour = data.date_paiement or date.today()
        if jour > date.today() or jour < f.date_emission:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Date de paiement entre l'émission et aujourd'hui.")
        f.statut, f.date_paiement = "payee", jour
    else:
        f.statut, f.date_paiement = "emise", None
    db.commit()
    return detail(f, db)


def _pdf(f: Facture, db: Session) -> bytes:
    e = f.entreprise
    logo = None
    if e.logo and stockage.chemin_absolu(e.logo).exists():
        logo = stockage.chemin_absolu(e.logo).read_bytes()
    origine = db.get(Facture, f.facture_origine_id) if f.facture_origine_id else None
    detail_tva_euros = [(t.taux, t.base_ht, t.tva) for t in detail_de(f)]
    pdf_simple = pdf_facture.generer(f, logo, detail_tva_euros, origine=origine)
    try:  # Factur-X : les données de la facture jointes au PDF, pour la facturation électronique
        xml = facturx.xml_cii(f, detail_tva_euros, origine=origine)
        return facturx.joindre(pdf_simple, xml, nom_fichier(f).removesuffix(".pdf"))
    except Exception:
        log.exception("Factur-X impossible pour la facture %s : PDF simple envoyé", f.numero)
        return pdf_simple


def nom_fichier(f: Facture) -> str:
    prefixe = {"avoir": "Avoir", "acompte": "Acompte"}.get(f.type, "Facture")
    return f"{prefixe}-{f.numero}.pdf"


@router.get("/{facture_id:uuid}/pdf")
def pdf(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = _charger(db, facture_id, user)
    return Response(
        _pdf(f, db), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nom_fichier(f)}"', "Cache-Control": "private, no-store"},
    )


@router.post("/{facture_id:uuid}/envoyer", response_model=FactureDetail)
def envoyer(facture_id: uuid.UUID, data: Envoi, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = _charger(db, facture_id, user)
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)
    e = f.entreprise
    nom = " ".join(e.nom.split())
    quoi = {"avoir": "avoir", "acompte": "facture d'acompte"}.get(f.type, "facture")
    if f.type == "avoir":
        montant_texte = f"Montant : {pdf_facture.montant(-f.total_ttc_centimes / 100).replace(chr(160), ' ')} TTC en votre faveur."
    else:
        montant_texte = (f"Montant à régler : {pdf_facture.montant(a_payer(f) / 100).replace(chr(160), ' ')} TTC, "
                         f"avant le {f.date_echeance.strftime('%d/%m/%Y')}.")
    corps = data.message.strip() or (
        f"Bonjour,\n\nVeuillez trouver ci-joint notre {quoi} {f.numero} pour : {f.titre}.\n"
        f"{montant_texte}\n\nCordialement,\n{nom}"
    )
    piece = (nom_fichier(f), _pdf(f, db), "application/pdf")
    try:
        email.envoyer(str(data.email), f"{quoi[0].upper()}{quoi[1:]} {f.numero} – {nom}", corps, pieces_jointes=[piece],
                      repondre_a=e.email_contact or user.email)
    except email.EnvoiImpossible as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(err))
    if data.copie and user.email.lower() != str(data.email).lower():
        try:
            email.envoyer(user.email, f"[Copie] {quoi[0].upper()}{quoi[1:]} {f.numero} pour {data.email}", corps,
                          pieces_jointes=[piece])
        except email.EnvoiImpossible:
            pass
    envois.echec(cle)
    f.envoye_le, f.envoye_a = datetime.now(timezone.utc), str(data.email)
    db.commit()
    return detail(f, db)


@router.post("/{facture_id:uuid}/relancer", response_model=FactureDetail)
def relancer(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Relance de paiement tout de suite (même texte que la relance automatique, PDF joint)."""
    f = _charger(db, facture_id, user)
    if f.type == "avoir" or f.statut == "payee" or avoir_de(db, f) is not None or a_payer(f) <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Rien à relancer : la facture est payée ou annulée.")
    if not (f.envoye_a or f.client_email):
        raise HTTPException(status.HTTP_409_CONFLICT, "Envoyez d'abord la facture au client par e-mail.")
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)
    try:
        if not relances.relancer_facture(db, f, datetime.now(timezone.utc)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Une relance vient d'être envoyée.")
    except email.EnvoiImpossible as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(err))
    envois.echec(cle)
    return detail(f, db)
