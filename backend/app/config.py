from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

RACINE = Path(__file__).resolve().parents[2]  # backend/app/config.py → racine du dépôt


class Settings(BaseSettings):
    # Le .env à la racine du dépôt, d'où que l'API soit lancée
    model_config = SettingsConfigDict(env_file=RACINE / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://dicto:dicto@localhost:5432/dicto"
    jwt_secret: str = "change-moi"
    jwt_expire_minutes: int = 60
    # Administrateurs de Dicto (vous) : adresses séparées par des virgules, dans le .env seulement, jamais dans le code
    admin_emails: str = ""
    relances_actives: bool = True  # tâche de fond des relances automatiques (chaque entreprise choisit en plus)
    cookie_secure: bool = False  # True en prod (HTTPS obligatoire)
    frontend_url: str = "http://localhost:3000"

    # E-mails (vide = mode dev : les e-mails s'affichent dans le terminal)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_utilisateur: str = ""
    smtp_mot_de_passe: str = ""
    smtp_expediteur: str = "Dicto <no-reply@dicto.fr>"
    # Documents envoyés par les utilisateurs
    dossier_documents: str = "uploads"
    taille_max_document_mo: int = 10

    # Recherche dans les documents (RAG)
    # "local" : modèle d'embeddings sur le serveur, rien ne sort (téléchargé au premier usage)
    # "mots_cles" : sans modèle, pour les tests
    embeddings_fournisseur: str = "local"
    embeddings_modele: str = "minishlab/potion-multilingual-128M"

    # Transcription de la dictée
    # "whisper_cpp" : whisper.cpp en local (gratuit, rien ne sort) ; "mistral" : API française (UE) ;
    # "groq" : API gratuite (États-Unis)
    transcription_moteur: str = "whisper_cpp"
    whisper_binaire: str = "whisper-cli"
    whisper_modele: str = "modeles/ggml-large-v3-turbo.bin"  # relatif au dossier backend
    ffmpeg_binaire: str = "ffmpeg"

    # Clé Fernet pour chiffrer les données sensibles en base (secret 2FA...).
    # Générer : python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    data_encryption_key: str = ""

    # Rédaction du devis
    # "ollama" : modèle local, gratuit, rien ne sort ; "mistral" : API française, données dans l'UE ;
    # "groq" : API gratuite (États-Unis, sans entraînement)
    llm_fournisseur: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_modele: str = "qwen2.5:7b"
    mistral_api_key: str = ""
    mistral_modele: str = "mistral-medium-latest"
    mistral_transcription_modele: str = "voxtral-mini-latest"
    # Prix fournisseurs : recherche sur internet par l'API Mistral (outil web_search). Il faut MISTRAL_API_KEY,
    # quel que soit LLM_FOURNISSEUR. false = comparaison avec les tarifs importés seulement.
    recherche_prix_internet: bool = True
    mistral_modele_recherche: str = "mistral-medium-latest"
    # Connexion avec Google / Microsoft (SSO). Vide = bouton masqué. Voir README, « Connexion Google et Microsoft ».
    google_client_id: str = ""
    google_client_secret: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant: str = "common"  # "common" = comptes pro et perso ; ou l'identifiant d'un annuaire précis

    groq_api_key: str = ""
    groq_modele: str = "openai/gpt-oss-120b"
    groq_transcription_modele: str = "whisper-large-v3-turbo"

    # Adresse qui reçoit une alerte quand l'API plante (erreur 500). Vide = pas d'alerte.
    alerte_email: str = ""

    # Version des conditions générales et de la politique de confidentialité acceptées à l'inscription.
    # À changer (date du jour) à chaque modification de ces textes : elle est enregistrée avec le compte.
    conditions_version: str = "2026-12-17"

    # Production : documentation de l'API cachée, secrets obligatoires (voir verifier_production)
    production: bool = False


def verifier_production(s: Settings) -> list[str]:
    """Ce qui empêche de démarrer en production (un secret par défaut ouvrirait tous les comptes)."""
    if not s.production:
        return []
    erreurs = []
    if s.jwt_secret in ("", "change-moi") or len(s.jwt_secret) < 32:
        erreurs.append("JWT_SECRET doit être un secret d'au moins 32 caractères (openssl rand -hex 32).")
    if not s.data_encryption_key:
        erreurs.append("DATA_ENCRYPTION_KEY est obligatoire.")
    if not s.cookie_secure:
        erreurs.append("COOKIE_SECURE doit valoir true (https).")
    if not s.frontend_url.startswith("https://"):
        erreurs.append("FRONTEND_URL doit commencer par https://")
    if s.database_url.startswith("sqlite"):
        erreurs.append("DATABASE_URL doit pointer vers PostgreSQL.")
    return erreurs


settings = Settings()
