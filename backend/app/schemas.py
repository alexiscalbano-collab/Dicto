import uuid
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.metiers import Metier


class Inscription(BaseModel):
    entreprise: str = Field(min_length=2, max_length=200)
    email: EmailStr
    mot_de_passe: str = Field(min_length=12, max_length=128)
    accepte_conditions: bool = False  # case « J'accepte les conditions générales » (obligatoire)
    metier: Metier | None = None  # vide : choisi à la première connexion (écran « Quel est votre métier ? »)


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
    """etape = 'complet' (access_token rempli), '2fa' ou 'email' (token_temporaire rempli : code à saisir)."""

    etape: str
    access_token: str | None = None
    token_type: str = "bearer"
    token_temporaire: str | None = None
    methode: str | None = None  # "app" | "email" quand etape = "2fa"
    email: str | None = None  # quand etape = "inscription" (connexion Google / Microsoft sans compte Dicto)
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
    metier: Metier = "batiment"  # adapte les textes de l'application (app/metiers.py)
    metier_a_choisir: bool = False  # première connexion du responsable : écran « Quel est votre métier ? »
    a_mot_de_passe: bool = True  # False : compte créé avec Google / Microsoft, sans mot de passe
    comptes_lies: list["CompteLie"] = []
    admin: bool = False  # administrateur de Dicto
    formule: str = "decouverte"
    formule_offerte: bool = False


class CompteLie(BaseModel):
    fournisseur: str  # google | microsoft
    email: str | None = None


class InscriptionSSO(BaseModel):
    jeton: str
    entreprise: str = Field(min_length=2, max_length=200)
    accepte_conditions: bool = False
    metier: Metier | None = None


class JetonSSO(BaseModel):
    jeton: str


class MotDePasseOublie(BaseModel):
    email: EmailStr


class Reinitialisation(BaseModel):
    jeton: str = Field(max_length=200)
    mot_de_passe: str = Field(min_length=12, max_length=128)


class NouveauMotDePasse(BaseModel):
    mot_de_passe: str = Field(min_length=12, max_length=128)
    mot_de_passe_actuel: str | None = None  # obligatoire si le compte a déjà un mot de passe


class SessionOut(BaseModel):
    id: uuid.UUID
    appareil: str | None
    ip: str | None
    derniere_activite: datetime
    actuelle: bool


# ---------- Documents ----------

Categorie = Literal["tarifs", "fournisseur", "ancien_devis", "legal", "autre"]  # fournisseur : prix d'achat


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


Moi.model_rebuild()
