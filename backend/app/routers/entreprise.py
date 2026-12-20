"""Profil de l'entreprise : informations légales imprimées sur les devis, et logo."""
import io
import re

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.metiers import Metier, profil
from app.models import Entreprise, Utilisateur
from app.security import utilisateur_courant
from app.services import stockage

router = APIRouter(prefix="/entreprise", tags=["Entreprise"])

LOGO_MAX_OCTETS = 2 * 1024 * 1024
LOGO_COTE_MAX = 800  # pixels

# Valeurs proposées tant que rien n'a été saisi
PAR_DEFAUT = {
    "assurance_zone": "France métropolitaine",
    "validite_jours": 30,
    "delai_paiement_jours": 30,
    "metier": "batiment",
    "clients_particuliers": True,
    "relances_auto": False,
    "devis_gratuit": True,
    "franchise_tva": False,
    "gestion_dechets": "Les déchets du chantier sont triés et évacués par nos soins vers une déchetterie professionnelle agréée ; leur coût est compris dans le prix.",
}

# Ce qui doit être rempli pour sortir un devis conforme (le reste dépend du métier : voir obligatoires())
OBLIGATOIRES = {
    "nom": "nom de l'entreprise",
    "forme_juridique": "forme juridique",
    "adresse": "adresse",
    "code_postal": "code postal",
    "ville": "ville",
    "siret": "SIRET",
}


def obligatoires(e: Entreprise) -> dict[str, str]:
    champs = dict(OBLIGATOIRES)
    p = profil(valeur(e, "metier"))
    if p.assurance_obligatoire:
        champs["assurance_nom"] = "assureur décennale" if p.zone_assurance else "assureur"
    if p.zone_assurance:
        champs["assurance_zone"] = "zone couverte par l'assurance"
    if valeur(e, "clients_particuliers"):
        champs["mediateur_nom"] = "médiateur de la consommation"
    return champs


def valeur(e: Entreprise, champ: str):
    v = getattr(e, champ)
    if v is None and champ == "conditions_paiement":
        return profil(e.metier).conditions_paiement  # dépend du métier
    return PAR_DEFAUT.get(champ) if v is None else v


def champs_manquants(e: Entreprise) -> list[str]:
    return [libelle for champ, libelle in obligatoires(e).items() if not str(valeur(e, champ) or "").strip()]


def siret_valide(siret: str) -> bool:
    """14 chiffres et clé de Luhn (La Poste a sa propre règle)."""
    if not re.fullmatch(r"\d{14}", siret):
        return False
    if siret.startswith("356000000"):
        return sum(int(c) for c in siret) % 5 == 0
    total = 0
    for i, c in enumerate(reversed(siret)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


# ---------- Schémas ----------

class Profil(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    forme_juridique: str = Field(default="", max_length=40)
    capital: str = Field(default="", max_length=40)
    adresse: str = Field(default="", max_length=200)
    code_postal: str = Field(default="", max_length=10)
    ville: str = Field(default="", max_length=100)
    telephone: str = Field(default="", max_length=30)
    email_contact: EmailStr | None = None
    siret: str = Field(default="", max_length=20)
    immatriculation: str = Field(default="", max_length=80)
    tva_intracom: str = Field(default="", max_length=20)
    franchise_tva: bool = False
    assurance_nom: str = Field(default="", max_length=120)
    assurance_coordonnees: str = Field(default="", max_length=200)
    assurance_contrat: str = Field(default="", max_length=60)
    assurance_zone: str = Field(default="", max_length=120)
    mediateur_nom: str = Field(default="", max_length=120)
    mediateur_site: str = Field(default="", max_length=200)
    validite_jours: int = Field(default=30, ge=1, le=365)
    delai_paiement_jours: int = Field(default=30, ge=0, le=60)  # factures ; 60 jours au plus (Code de commerce)
    metier: Metier = "batiment"
    metier_precision: str = Field(default="", max_length=80)  # pour « Autre activité » : « paysagiste »
    clients_particuliers: bool = True  # médiateur de la consommation et délai de rétractation
    relances_auto: bool = False  # e-mail au client : facture en retard (3 fois), devis sans réponse (1 fois)
    devis_gratuit: bool = True
    conditions_paiement: str = Field(default="", max_length=300)
    gestion_dechets: str = Field(default="", max_length=400)

    @field_validator("siret")
    @classmethod
    def _siret(cls, v: str) -> str:
        v = re.sub(r"\s", "", v)
        if v and not siret_valide(v):
            raise ValueError("SIRET invalide : 14 chiffres attendus (vérifiez qu'il n'y a pas de faute de frappe)")
        return v

    @field_validator("code_postal")
    @classmethod
    def _code_postal(cls, v: str) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"\d{5}", v):
            raise ValueError("Code postal : 5 chiffres")
        return v

    @field_validator("tva_intracom")
    @classmethod
    def _tva(cls, v: str) -> str:
        v = re.sub(r"\s", "", v).upper()
        if v and not re.fullmatch(r"FR[0-9A-Z]{2}\d{9}", v):
            raise ValueError("N° de TVA intracommunautaire : FR + 2 caractères + 9 chiffres")
        return v


class ProfilSortie(Profil):
    email_contact: str | None = None
    a_un_logo: bool
    manquants: list[str]  # ce qu'il reste à remplir pour sortir un devis conforme
    modifiable: bool  # seul le patron modifie les informations légales


def sortie(e: Entreprise, user: Utilisateur) -> ProfilSortie:
    champs = {c: valeur(e, c) for c in Profil.model_fields if c != "nom"}
    champs = {c: ("" if v is None else v) for c, v in champs.items()}
    champs["email_contact"] = e.email_contact or None
    return ProfilSortie(
        nom=e.nom, **champs, a_un_logo=bool(e.logo), manquants=champs_manquants(e), modifiable=user.role == "patron"
    )


def _patron(user: Utilisateur) -> None:
    if user.role != "patron":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul le responsable de l'entreprise peut modifier ces informations.")


class ChoixMetier(BaseModel):
    metier: Metier
    precision: str = Field(default="", max_length=80)


# ---------- Routes ----------

@router.put("/metier", response_model=ProfilSortie)
def choisir_metier(data: ChoixMetier, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Écran « Quel est votre métier ? » de la première connexion ; modifiable ensuite dans Mon entreprise."""
    _patron(user)
    e = user.entreprise
    e.metier = data.metier
    e.metier_precision = (" ".join(data.precision.split()) or None) if data.metier == "autre" else None
    db.commit()
    return sortie(e, user)


@router.get("", response_model=ProfilSortie)
def lire(user: Utilisateur = Depends(utilisateur_courant)):
    return sortie(user.entreprise, user)


@router.put("", response_model=ProfilSortie)
def modifier(data: Profil, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    _patron(user)
    e = user.entreprise
    for champ, v in data.model_dump().items():
        if isinstance(v, str):
            v = v.strip() or None  # vide = valeur par défaut (conditions de paiement, déchets...)
        if champ == "nom" and not v:
            continue
        setattr(e, champ, v)
    db.commit()
    return sortie(e, user)


@router.post("/logo", response_model=ProfilSortie)
def envoyer_logo(fichier: UploadFile, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Logo PNG ou JPEG. L'image est relue et réenregistrée en PNG : on ne garde jamais le fichier envoyé tel quel."""
    _patron(user)
    contenu = fichier.file.read(LOGO_MAX_OCTETS + 1)
    if len(contenu) > LOGO_MAX_OCTETS:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Logo trop lourd (2 Mo maximum).")
    if not (contenu.startswith(b"\x89PNG\r\n\x1a\n") or contenu.startswith(b"\xff\xd8\xff")):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Logo au format PNG ou JPEG uniquement.")
    try:
        Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse les images piégées (« bombes de décompression »)
        image = Image.open(io.BytesIO(contenu))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Image illisible.")
    image = image.convert("RGBA")
    image.thumbnail((LOGO_COTE_MAX, LOGO_COTE_MAX))
    sortie_png = io.BytesIO()
    image.save(sortie_png, format="PNG", optimize=True)  # sans les métadonnées (EXIF, GPS...)

    e = user.entreprise
    chemin = f"{e.id}/logo.png"
    stockage.enregistrer(chemin, sortie_png.getvalue())
    e.logo = chemin
    db.commit()
    return sortie(e, user)


@router.get("/logo")
def lire_logo(user: Utilisateur = Depends(utilisateur_courant)):
    e = user.entreprise
    if not e.logo or not stockage.chemin_absolu(e.logo).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de logo")
    return Response(
        stockage.chemin_absolu(e.logo).read_bytes(), media_type="image/png", headers={"Cache-Control": "private, no-cache"}
    )


@router.delete("/logo", response_model=ProfilSortie)
def supprimer_logo(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    _patron(user)
    e = user.entreprise
    if e.logo:
        stockage.supprimer(e.logo)
        e.logo = None
        db.commit()
    return sortie(e, user)
