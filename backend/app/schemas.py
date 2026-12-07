import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class Inscription(BaseModel):
    entreprise: str = Field(min_length=2, max_length=200)
    email: EmailStr
    mot_de_passe: str = Field(min_length=12, max_length=128)


class Code2FA(BaseModel):
    token_temporaire: str
    code: str = Field(pattern=r"^\d{6}$")


class CodeSeul(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class Desactivation2FA(BaseModel):
    mot_de_passe: str
    code: str = Field(pattern=r"^\d{6}$")


class EmailSeul(BaseModel):
    email: EmailStr


class TokenTemporaire(BaseModel):
    token_temporaire: str


class ReponseConnexion(BaseModel):
    """etape = 'complet' (access_token rempli) ou '2fa' (token_temporaire rempli)."""

    etape: str
    access_token: str | None = None
    token_type: str = "bearer"
    token_temporaire: str | None = None
    methode: str | None = None  # "app" | "email" quand etape = "2fa"
    email_masque: str | None = None  # ex. a***@gmail.com


class Activation2FA(BaseModel):
    secret: str
    otpauth_uri: str  # à afficher en QR code dans l'appli


class Moi(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    entreprise: str
    totp_actif: bool  # double authentification active
    methode_2fa: str | None = None  # "app" | "email"
    email_2fa: str | None = None  # masqué


class SessionOut(BaseModel):
    id: uuid.UUID
    appareil: str | None
    ip: str | None
    derniere_activite: datetime
    actuelle: bool


# ---------- Documents ----------

Categorie = Literal["tarifs", "ancien_devis", "legal", "autre"]


class DocumentOut(BaseModel):
    id: uuid.UUID
    nom: str
    categorie: str
    extension: str
    taille: int
    statut: str  # pret | vide | erreur
    message: str | None
    nb_caracteres: int
    nb_morceaux: int  # passages indexés pour la recherche
    a_preparer: bool  # lisible mais pas encore (ou plus) indexé pour la recherche
    created_at: datetime


class ModificationDocument(BaseModel):
    categorie: Categorie


class DocumentDetail(DocumentOut):
    apercu: str | None  # début du texte extrait
    apercu_tronque: bool


class ResultatRecherche(BaseModel):
    document_id: uuid.UUID
    nom: str
    categorie: str
    contexte: str
    contenu: str
    score: float


class BilanIndexation(BaseModel):
    documents: int
    passages: int
