from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    database_url: str = "postgresql+psycopg://dicto:dicto@localhost:5432/dicto"
    jwt_secret: str = "change-moi"
    jwt_expire_minutes: int = 60
    cookie_secure: bool = False  # True en prod (HTTPS obligatoire)
    frontend_url: str = "http://localhost:3000"

    # E-mails (vide = mode dev : les e-mails s'affichent dans le terminal)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_utilisateur: str = ""
    smtp_mot_de_passe: str = ""
    smtp_expediteur: str = "Dicto <no-reply@dicto.fr>"
    # Documents envoyés par les artisans
    dossier_documents: str = "uploads"
    taille_max_document_mo: int = 10

    # Recherche dans les documents (RAG)
    # "local" : modèle d'embeddings sur le serveur, rien ne sort (téléchargé au premier usage)
    # "mots_cles" : sans modèle, pour les tests
    embeddings_fournisseur: str = "local"
    embeddings_modele: str = "minishlab/potion-multilingual-128M"

    # Transcription de la dictée
    # "whisper_cpp" : whisper.cpp en local (gratuit, rien ne sort) ; "openai" : API payante
    transcription_moteur: str = "whisper_cpp"
    whisper_binaire: str = "whisper-cli"
    whisper_modele: str = "modeles/ggml-large-v3-turbo.bin"  # relatif au dossier backend
    ffmpeg_binaire: str = "ffmpeg"

    # Clé Fernet pour chiffrer les données sensibles en base (secret 2FA...).
    # Générer : python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    data_encryption_key: str = ""

    # Rédaction du devis
    # "ollama" : modèle local, gratuit, rien ne sort ; "claude" : API Anthropic (payant, meilleure qualité)
    llm_fournisseur: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_modele: str = "qwen2.5:7b"
    claude_modele: str = "claude-sonnet-5-5"
    anthropic_api_key: str = ""
    openai_api_key: str = ""


settings = Settings()
