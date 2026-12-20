"""Prix fournisseurs : réglages (fournisseurs suivis, coefficient), comparaison des prix d'un devis,
et reprise d'un prix fournisseur dans une ligne du devis."""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import LigneDevis, Utilisateur
from app.services.devis_enregistres import DevisDetail, centimes, charger, detail
from app.security import utilisateur_courant
from app.services import prix_fournisseurs as pf

router = APIRouter(tags=["Prix fournisseurs"])


class Reglages(BaseModel):
    fournisseurs: list[str] = Field(default_factory=list, max_length=30)
    coef_marge: float = Field(default=1.0, ge=1.0, le=5.0)

    @field_validator("fournisseurs")
    @classmethod
    def _propres(cls, v: list[str]) -> list[str]:
        vus, propres = set(), []
        for f in v:
            f = " ".join(str(f).split())[:60]
            if f and f.lower() not in vus:
                vus.add(f.lower())
                propres.append(f)
        return propres


class EtatPrix(Reglages):
    fournisseurs_detectes: list[str]  # cités dans ses documents, pas encore suivis
    internet_disponible: bool
    quota_mensuel: int
    recherches_utilisees: int
    recherches_restantes: int


class Offre(BaseModel):
    fournisseur: str
    designation: str
    prix_ht: float | None
    prix_ttc: float | None
    prix_reference_ht: float  # prix d'achat HT, pour comparer
    promo: bool
    prix_avant_promo: float | None
    fin_promo: date | None
    origine: str  # document | internet
    source: str | None
    document_id: str | None
    url: str | None
    releve_le: date | None


class LignePrix(BaseModel):
    ligne_id: str
    libelle: str
    quantite: float
    unite: str
    prix_actuel: float
    offres: list[Offre]


class EtatInternet(BaseModel):
    demande: bool
    fait: bool
    message: str | None
    restantes: int


class Comparaison(BaseModel):
    lignes: list[LignePrix]
    internet: EtatInternet
    coef_marge: float


class DemandeComparaison(BaseModel):
    internet: bool = False


class Reprise(BaseModel):
    prix_achat_ht: float = Field(gt=0, lt=pf.PRIX_MAX)
    fournisseur: str = Field(min_length=1, max_length=120)
    designation: str = Field(default="", max_length=200)
    fin_promo: date | None = None
    url: str | None = Field(default=None, max_length=500)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        if v and not v.startswith(("https://", "http://")):
            raise ValueError("Adresse invalide.")
        return v or None


def _etat(db: Session, user: Utilisateur) -> EtatPrix:
    e = user.entreprise
    suivis = pf.fournisseurs_suivis(e)
    deja = {f.lower() for f in suivis}
    quota = pf.quota(e)
    faites = pf.utilisees(db, e.id)
    return EtatPrix(
        fournisseurs=suivis, coef_marge=pf.coef(e),
        fournisseurs_detectes=[f for f in pf.detecter_fournisseurs(db, e.id) if f.lower() not in deja],
        internet_disponible=pf.internet_disponible(), quota_mensuel=quota,
        recherches_utilisees=faites, recherches_restantes=max(0, quota - faites),
    )


@router.get("/prix-fournisseurs", response_model=EtatPrix)
def etat(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return _etat(db, user)


@router.put("/prix-fournisseurs", response_model=EtatPrix)
def regler(data: Reglages, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    if user.role != "patron":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul le responsable de l'entreprise peut modifier ces réglages.")
    e = user.entreprise
    e.fournisseurs = data.fournisseurs
    e.coef_marge = round(data.coef_marge, 2)
    db.commit()
    return _etat(db, user)


@router.post("/devis/{devis_id:uuid}/prix-fournisseurs", response_model=Comparaison)
def comparer(devis_id: uuid.UUID, data: DemandeComparaison, user: Utilisateur = Depends(utilisateur_courant),
             db: Session = Depends(get_db)):
    """Offres des tarifs importés, et d'internet si demandé (dans la limite du quota de la formule)."""
    d = charger(db, devis_id, user)
    return pf.comparer(db, user.entreprise, list(d.lignes), data.internet)


@router.post("/devis/{devis_id:uuid}/lignes/{ligne_id:uuid}/prix-fournisseur", response_model=DevisDetail)
def reprendre(devis_id: uuid.UUID, ligne_id: uuid.UUID, data: Reprise, user: Utilisateur = Depends(utilisateur_courant),
              db: Session = Depends(get_db)):
    """Prix de vente = prix d'achat × coefficient de l'entreprise. La ligne devient « validée » par le professionnel."""
    d = charger(db, devis_id, user)
    if d.signe_le:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a été accepté en ligne par le client : il ne se modifie plus.")
    ligne = db.get(LigneDevis, ligne_id)
    if ligne is None or ligne.devis_id != d.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ligne introuvable.")
    k = pf.coef(user.entreprise)
    vente = round(data.prix_achat_ht * k, 2)
    achat = f"{data.prix_achat_ht:.2f}".replace(".", ",")
    promo = f", promo jusqu'au {data.fin_promo:%d/%m/%Y}" if data.fin_promo else ""
    marge = f" × {k:g}".replace(".", ",") if k != 1 else ""
    ligne.prix_unitaire_centimes = centimes(vente)
    ligne.statut = "valide"
    ligne.remarque = f"Achat {achat} € HT chez {data.fournisseur}{promo}{marge}"[:300]
    ligne.source_document_id = None
    ligne.source_nom = data.fournisseur
    ligne.source_extrait = (data.url or data.designation or data.fournisseur)[:2000]
    d.lien_empreinte = d.lien_expire_le = None  # le client ne doit pas accepter l'ancienne version
    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return detail(d)
