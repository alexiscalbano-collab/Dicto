"""Factures : émission figée à partir d'un devis prêt (facture, acompte, avoir), numérotation continue, montants,
présentation, PDF avec Factur-X. Les routes sont dans app/routers/factures.py.

Une facture émise ne se modifie ni ne se supprime (numérotation continue, conservation 10 ans) :
tout ce qu'elle affiche est copié au moment de l'émission. Seuls changent ensuite le paiement et l'envoi.
"""
import hashlib
import logging
import uuid
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Devis, Entreprise, Facture, Utilisateur
from app.security import verifier_appartenance
from app.services import facturx, langues, pdf_facture, stockage
from app.services.devis_enregistres import (
    COMPTES_DANS_LE_TOTAL,
    DetailTva,
    detail_tva,
    problemes,
    taux_applique,
    taux_ligne,
    total_ligne,
    totaux,
)
from app.services.entreprise import valeur

log = logging.getLogger("dicto.factures")
CHAMPS_EMETTEUR = (
    "nom", "forme_juridique", "capital", "adresse", "code_postal", "ville", "telephone", "email_contact", "siret",
    "immatriculation", "tva_intracom", "franchise_tva", "assurance_nom", "assurance_coordonnees", "assurance_contrat",
    "assurance_zone", "metier", "clients_particuliers",
)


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
    electronique: bool  # PDF avec le XML Factur-X (facture électronique) ; sinon PDF simple
    langue: str  # fr = PDF en français seul ; sinon bilingue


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
        electronique=f.facturx if f.facturx is not None else bool(f.emetteur.get("tva_intracom")),
        langue=langues.valide(f.langue),
    )


def _prochain_numero(db: Session, entreprise_id: uuid.UUID, annee: int) -> str:
    prefixe = f"F-{annee}-"
    numeros = db.scalars(
        select(Facture.numero).where(Facture.entreprise_id == entreprise_id, Facture.numero.like(f"{prefixe}%"))
    ).all()
    suivant = max((int(n.removeprefix(prefixe)) for n in numeros if n.removeprefix(prefixe).isdigit()), default=0) + 1
    return f"{prefixe}{suivant:04d}"


def charger(db: Session, facture_id: uuid.UUID, user: Utilisateur) -> Facture:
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


def acomptes_valables(db: Session, d: Devis) -> list[Facture]:
    """Acomptes du devis qui n'ont pas été annulés par un avoir."""
    return [
        a for a in db.scalars(select(Facture).where(Facture.devis_id == d.id, Facture.type == "acompte").order_by(Facture.numero))
        if avoir_de(db, a) is None
    ]


def facture_valable(db: Session, d: Devis) -> Facture | None:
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
        langue=langues.valide(d.langue),
    )


def figer_traductions(champs: dict, traductions: dict | None) -> dict:
    """Traductions utiles à la facture, figées comme le reste : celles du devis pour ses textes."""
    if champs.get("langue", "fr") == "fr":
        return {**champs, "traductions": None}
    textes = [champs.get("titre"), champs.get("mention_exoneration"), *(l["libelle"] for l in champs["lignes"])]
    gardees = {t: v for t, v in (traductions or {}).items() if t in textes}
    return {**champs, "traductions": gardees or None}


def figer(d: Devis, data: Emission, aujourd_hui: date, acomptes: list[Facture]) -> dict:
    """Facture du devis : toutes les lignes comptées, moins les acomptes déjà facturés."""
    lignes = [
        {"libelle": l.libelle, "quantite": l.quantite, "unite": l.unite, "taux_tva": taux_ligne(d, l),
         "prix_unitaire_centimes": l.prix_unitaire_centimes, "total_centimes": total_ligne(l)}
        for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL
    ]
    montants = _totaux_lignes(lignes, taux_applique(d))
    deduits = [{"numero": a.numero, "date": a.date_emission.isoformat(), "ttc_centimes": a.total_ttc_centimes} for a in acomptes]
    reste = montants["total_ttc_centimes"] - sum(a["ttc_centimes"] for a in deduits)
    return figer_traductions(dict(**_base(d, data, aujourd_hui), type="facture", lignes=lignes, **montants,
                                  acomptes_deduits=deduits or None, reste_a_payer_centimes=reste if deduits else None), d.traductions)


def figer_acompte(d: Devis, pourcentage: float, aujourd_hui: date) -> dict:
    """Acompte : une ligne par taux de TVA du devis, au prorata."""
    t = totaux(d)
    part = Decimal(str(pourcentage)) / 100
    lignes = []
    traduites = dict(d.traductions or {})
    L = langues.Bilingue(d.langue)
    for x in t.detail_tva:
        if x.base_ht == 0:
            continue
        ht = int((Decimal(str(x.base_ht)) * 100 * part).quantize(Decimal("1"), ROUND_HALF_UP))
        libelle = f"Acompte de {pourcentage:g} % sur le devis n° {d.numero}"
        traduit = L.cle("acompte_ligne", p=f"{pourcentage:g}".replace(".", ","), n=d.numero)
        if len(t.detail_tva) > 1:
            libelle += f" (part à {x.taux:g} % de TVA)"
            traduit += L.cle("acompte_part", t=f"{x.taux:g}".replace(".", ","))
        if traduit:
            traduites[libelle.replace(".", ",")] = traduit
        lignes.append({"libelle": libelle.replace(".", ","), "quantite": 1, "unite": "forfait", "taux_tva": x.taux,
                       "prix_unitaire_centimes": ht, "total_centimes": ht})
    base = _base(d, Emission(), aujourd_hui)
    base["date_execution"] = aujourd_hui
    return figer_traductions(dict(**base, type="acompte", pourcentage=pourcentage, lignes=lignes,
                                  **_totaux_lignes(lignes, taux_applique(d))), traduites)


def inserer(db: Session, entreprise_id: uuid.UUID, champs: dict) -> Facture:
    """Attribue le numéro suivant, enregistre (en réessayant si deux émissions visent le même numéro), puis archive
    le PDF : c'est ce fichier-là, figé, que l'on téléchargera, enverra et conservera."""
    essai = Facture(**champs)
    if facturx.autoliquidation(essai) and not (champs.get("client_siren") or "").strip():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Autoliquidation de la TVA : indiquez le SIREN du client, obligatoire sur cette facture.")
    for _ in range(3):
        f = Facture(entreprise_id=entreprise_id, numero=_prochain_numero(db, entreprise_id, champs["date_emission"].year), **champs)
        db.add(f)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(f)
        archiver(f, db)
        return f
    raise HTTPException(status.HTTP_409_CONFLICT, "Réessayez dans un instant.")


def devis_pret(db: Session, devis_id: uuid.UUID, user: Utilisateur, quoi: str) -> Devis:
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    manque = problemes(d)
    if not d.entreprise.franchise_tva and not (d.entreprise.tva_intracom or "").strip():
        manque.append("Mon entreprise : n° de TVA intracommunautaire (obligatoire sur une facture)")
    if manque:
        raise HTTPException(status.HTTP_409_CONFLICT, f"À compléter avant {quoi} : " + " ; ".join(manque))
    return d


class FacturesDuDevis(BaseModel):
    factures: list[FactureResume]  # acomptes, facture et avoirs, dans l'ordre d'émission
    facture_possible: bool  # pas encore de facture valable
    acompte_possible: bool
    acomptes_pourcentage: float  # déjà facturés (hors acomptes annulés)


def generer_pdf(f: Facture, db: Session) -> tuple[bytes, bool]:
    """Fabrique le PDF (Factur-X si possible). Renvoie (PDF, Factur-X joint ou non)."""
    e = f.entreprise
    logo = None
    if e.logo and stockage.chemin_absolu(e.logo).exists():
        logo = stockage.chemin_absolu(e.logo).read_bytes()
    origine = db.get(Facture, f.facture_origine_id) if f.facture_origine_id else None
    detail_tva_euros = [(t.taux, t.base_ht, t.tva) for t in detail_de(f)]
    pdf_simple = pdf_facture.generer(f, logo, detail_tva_euros, origine=origine)
    try:  # Factur-X : les données de la facture jointes au PDF, pour la facturation électronique
        xml = facturx.xml_cii(f, detail_tva_euros, origine=origine)
        return facturx.joindre(pdf_simple, xml, nom_fichier(f).removesuffix(".pdf")), True
    except facturx.FacturXImpossible as raison:
        log.info("Facture %s sans Factur-X (%s) : PDF simple", f.numero, raison)
    except Exception:
        log.exception("Factur-X impossible pour la facture %s : PDF simple", f.numero)
    return pdf_simple, False


def _chemin(f: Facture, suffixe: str = "") -> str:
    return f"{f.entreprise_id}/factures/{f.id}{suffixe}.pdf"


def archiver(f: Facture, db: Session) -> None:
    """Archive le PDF de la facture telle qu'émise, avec son empreinte."""
    contenu, avec_xml = generer_pdf(f, db)
    f.pdf_chemin = _chemin(f)
    stockage.enregistrer(f.pdf_chemin, contenu)
    f.pdf_empreinte = hashlib.sha256(contenu).hexdigest()
    f.facturx = avec_xml
    db.commit()


def archiver_acquittee(f: Facture, db: Session) -> None:
    """Paiement enregistré : archive la version « Payée le … » ; paiement annulé : la retire."""
    if f.pdf_acquitte_chemin:
        stockage.supprimer(f.pdf_acquitte_chemin)
        f.pdf_acquitte_chemin = None
    if f.statut == "payee":
        f.pdf_acquitte_chemin = _chemin(f, "-acquittee")
        stockage.enregistrer(f.pdf_acquitte_chemin, generer_pdf(f, db)[0])
    db.commit()


def pdf_de_facture(f: Facture, db: Session) -> bytes:
    """Le PDF archivé (version acquittée si la facture est payée). Facture d'avant l'archivage : archivée au passage."""
    if not f.pdf_chemin or not stockage.chemin_absolu(f.pdf_chemin).exists():
        archiver(f, db)
    if f.statut == "payee" and f.pdf_acquitte_chemin and stockage.chemin_absolu(f.pdf_acquitte_chemin).exists():
        return stockage.chemin_absolu(f.pdf_acquitte_chemin).read_bytes()
    contenu = stockage.chemin_absolu(f.pdf_chemin).read_bytes()
    if f.pdf_empreinte and hashlib.sha256(contenu).hexdigest() != f.pdf_empreinte:
        log.error("PDF archivé de la facture %s modifié sur le disque (empreinte différente)", f.numero)
    return contenu


def nom_fichier(f: Facture) -> str:
    prefixe = {"avoir": "Avoir", "acompte": "Acompte"}.get(f.type, "Facture")
    return f"{prefixe}-{f.numero}.pdf"
