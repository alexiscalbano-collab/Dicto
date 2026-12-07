"""Devis enregistrés : création depuis le brouillon de l'IA, liste, fiche, modification, suppression.

Les totaux sont toujours recalculés ici, à partir des lignes : jamais repris du navigateur.
Une ligne « à vérifier » ou « à compléter » n'entre pas dans le total tant que l'artisan ne l'a pas validée.
"""
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Devis, Document, LigneDevis, Utilisateur
from app.security import utilisateur_courant, verifier_appartenance
from app.services.devis import nombres

router = APIRouter(prefix="/devis", tags=["Devis enregistrés"])

StatutLigne = Literal["ok", "valide", "a_verifier", "a_completer"]
StatutDevis = Literal["brouillon", "envoye", "accepte", "refuse"]
COMPTES_DANS_LE_TOTAL = ("ok", "valide")


# ---------- Schémas ----------

class SourceEntree(BaseModel):
    document_id: uuid.UUID | None = None
    nom: str = Field(default="", max_length=255)
    extrait: str = Field(default="", max_length=5000)


class LigneEntree(BaseModel):
    libelle: str = Field(min_length=1, max_length=200)
    quantite: float = Field(gt=0, le=100_000)
    unite: str = Field(default="u", min_length=1, max_length=12)
    prix_unitaire: float = Field(ge=0, le=1_000_000)  # euros HT
    statut: StatutLigne = "valide"
    remarque: str | None = Field(default=None, max_length=300)
    source: SourceEntree | None = None


class Suggestion(BaseModel):
    libelle: str = Field(max_length=200)
    raison: str = Field(default="", max_length=300)


class DevisEntree(BaseModel):
    titre: str = Field(default="Devis", max_length=120)
    client: str = Field(default="", max_length=120)
    adresse: str = Field(default="", max_length=200)
    taux_tva: Literal[5.5, 10.0, 20.0] = 10.0
    lignes: list[LigneEntree] = Field(default_factory=list, max_length=100)
    suggestions: list[Suggestion] = Field(default_factory=list, max_length=10)


class Creation(DevisEntree):
    dictee: str = Field(default="", max_length=8000)


class Modification(DevisEntree):
    statut: StatutDevis = "brouillon"


class SourceSortie(BaseModel):
    document_id: str | None
    nom: str
    extrait: str


class LigneSortie(BaseModel):
    id: str
    libelle: str
    quantite: float
    unite: str
    prix_unitaire: float
    total_ht: float
    statut: StatutLigne
    remarque: str | None
    source: SourceSortie | None


class Totaux(BaseModel):
    total_ht: float
    total_tva: float
    total_ttc: float
    total_a_verifier: float
    a_revoir: int


class DevisResume(Totaux):
    id: str
    numero: str
    titre: str
    client: str
    statut: StatutDevis
    created_at: datetime
    updated_at: datetime


class DevisDetail(DevisResume):
    adresse: str
    dictee: str
    taux_tva: float
    lignes: list[LigneSortie]
    suggestions: list[Suggestion]


# ---------- Calculs (centimes) ----------

def centimes(euros: float) -> int:
    return int(Decimal(str(euros)).quantize(Decimal("0.01"), ROUND_HALF_UP) * 100)


def total_ligne(l: LigneDevis) -> int:
    return int((Decimal(str(l.quantite)) * l.prix_unitaire_centimes).quantize(Decimal("1"), ROUND_HALF_UP))


def totaux(d: Devis) -> Totaux:
    ht = sum(total_ligne(l) for l in d.lignes if l.statut in COMPTES_DANS_LE_TOTAL)
    tva = int((Decimal(ht) * Decimal(str(d.taux_tva)) / 100).quantize(Decimal("1"), ROUND_HALF_UP))
    return Totaux(
        total_ht=ht / 100,
        total_tva=tva / 100,
        total_ttc=(ht + tva) / 100,
        total_a_verifier=sum(total_ligne(l) for l in d.lignes if l.statut == "a_verifier") / 100,
        a_revoir=sum(1 for l in d.lignes if l.statut not in COMPTES_DANS_LE_TOTAL),
    )


def resume(d: Devis) -> DevisResume:
    return DevisResume(
        id=str(d.id), numero=d.numero, titre=d.titre, client=d.client_nom, statut=d.statut,
        created_at=d.created_at, updated_at=d.updated_at, **totaux(d).model_dump(),
    )


def detail(d: Devis) -> DevisDetail:
    lignes = [
        LigneSortie(
            id=str(l.id), libelle=l.libelle, quantite=l.quantite, unite=l.unite,
            prix_unitaire=l.prix_unitaire_centimes / 100, total_ht=total_ligne(l) / 100,
            statut=l.statut, remarque=l.remarque,
            source=SourceSortie(
                document_id=str(l.source_document_id) if l.source_document_id else None,
                nom=l.source_nom or "", extrait=l.source_extrait or "",
            ) if l.source_nom else None,
        )
        for l in d.lignes
    ]
    return DevisDetail(
        **resume(d).model_dump(), adresse=d.client_adresse, dictee=d.dictee, taux_tva=d.taux_tva,
        lignes=lignes, suggestions=[Suggestion(**s) for s in (d.suggestions or [])],
    )


# ---------- Règles appliquées à chaque enregistrement ----------

def _statut_ligne(entree: LigneEntree, prix: int, extrait: str) -> StatutLigne:
    """Le navigateur propose un statut ; le serveur le corrige si besoin."""
    if prix == 0:
        return "a_completer"
    if entree.statut == "ok":
        # « vérifié » seulement si le prix figure toujours dans l'extrait source ; sinon c'est l'artisan qui l'a changé
        return "ok" if extrait and round(prix / 100, 2) in nombres(extrait) else "valide"
    if entree.statut == "a_completer":
        return "valide"  # un prix a été saisi
    return entree.statut


def _appliquer(d: Devis, data: DevisEntree, db: Session, user: Utilisateur) -> None:
    d.titre = data.titre.strip() or "Devis"
    d.client_nom = data.client.strip()
    d.client_adresse = data.adresse.strip()
    d.taux_tva = float(data.taux_tva)
    d.suggestions = [s.model_dump() for s in data.suggestions if s.libelle.strip()]
    d.lignes.clear()
    db.flush()
    for i, l in enumerate(data.lignes):
        prix = centimes(l.prix_unitaire)
        source = l.source if l.source and l.source.nom else None
        document_id = None
        if source and source.document_id:
            doc = db.get(Document, source.document_id)
            # une source ne peut pas pointer vers le document d'une autre entreprise
            document_id = doc.id if doc and doc.entreprise_id == user.entreprise_id else None
        extrait = source.extrait if source else ""
        statut_ligne = _statut_ligne(l, prix, extrait)
        d.lignes.append(
            LigneDevis(
                position=i,
                libelle=l.libelle.strip(),
                quantite=round(l.quantite, 3),
                unite=l.unite.strip() or "u",
                prix_unitaire_centimes=prix,
                statut=statut_ligne,
                remarque=None if statut_ligne in COMPTES_DANS_LE_TOTAL else l.remarque,
                source_document_id=document_id,
                source_nom=source.nom if source else None,
                source_extrait=extrait or None,
            )
        )


def _prochain_numero(db: Session, entreprise_id: uuid.UUID) -> str:
    annee = datetime.now(timezone.utc).year
    prefixe = f"D-{annee}-"
    numeros = db.scalars(
        select(Devis.numero).where(Devis.entreprise_id == entreprise_id, Devis.numero.like(f"{prefixe}%"))
    ).all()
    suivant = max((int(n.removeprefix(prefixe)) for n in numeros if n.removeprefix(prefixe).isdigit()), default=0) + 1
    return f"{prefixe}{suivant:03d}"


def _charger(db: Session, devis_id: uuid.UUID, user: Utilisateur) -> Devis:
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    return d


# ---------- Routes ----------

@router.get("", response_model=list[DevisResume])
def lister(limite: int = 50, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Devis de l'entreprise, du plus récemment modifié au plus ancien."""
    requete = (
        select(Devis).where(Devis.entreprise_id == user.entreprise_id)
        .order_by(Devis.updated_at.desc(), Devis.numero.desc()).limit(max(1, min(limite, 200)))
    )
    return [resume(d) for d in db.scalars(requete)]


@router.post("", response_model=DevisDetail, status_code=status.HTTP_201_CREATED)
def creer(data: Creation, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Enregistre un devis (en général le brouillon proposé par l'IA)."""
    for essai in range(3):  # deux créations simultanées peuvent viser le même numéro
        d = Devis(
            entreprise_id=user.entreprise_id, auteur_id=user.id,
            numero=_prochain_numero(db, user.entreprise_id), dictee=data.dictee.strip(),
        )
        db.add(d)
        _appliquer(d, data, db, user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(d)
        return detail(d)
    raise HTTPException(status.HTTP_409_CONFLICT, "Réessayez dans un instant.")


@router.get("/{devis_id:uuid}", response_model=DevisDetail)
def lire(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return detail(_charger(db, devis_id, user))


@router.put("/{devis_id:uuid}", response_model=DevisDetail)
def modifier(devis_id: uuid.UUID, data: Modification, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Remplace l'en-tête et toutes les lignes (le navigateur envoie le devis complet)."""
    d = _charger(db, devis_id, user)
    _appliquer(d, data, db, user)
    d.statut = data.statut
    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return detail(d)


@router.delete("/{devis_id:uuid}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    d = _charger(db, devis_id, user)
    db.delete(d)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
