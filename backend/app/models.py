import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Entreprise(Base):
    __tablename__ = "entreprises"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    nom: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(back_populates="entreprise", cascade="all, delete-orphan")


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entreprise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entreprises.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    mot_de_passe: Mapped[str] = mapped_column(String(255))  # hash Argon2
    role: Mapped[str] = mapped_column(String(20), default="employe")  # patron | employe
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)  # chiffré (Fernet)
    totp_actif: Mapped[bool] = mapped_column(Boolean, default=False)  # = double authentification active
    methode_2fa: Mapped[str | None] = mapped_column(String(10), nullable=True)  # "app" (QR code) | "email"
    email_2fa: Mapped[str | None] = mapped_column(String(320), nullable=True)  # adresse qui reçoit les codes
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    entreprise: Mapped[Entreprise] = relationship(back_populates="utilisateurs")
    sessions: Mapped[list["SessionAppareil"]] = relationship(back_populates="utilisateur", cascade="all, delete-orphan")
    codes_email: Mapped[list["CodeEmail"]] = relationship(cascade="all, delete-orphan")


class SessionAppareil(Base):
    """Une connexion sur un appareil (écran « Appareils connectés »)."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    appareil: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    derniere_activite: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    revoquee: Mapped[bool] = mapped_column(Boolean, default=False)

    utilisateur: Mapped[Utilisateur] = relationship(back_populates="sessions")


class CodeEmail(Base):
    """Code à 6 chiffres envoyé par e-mail. On ne stocke que son empreinte (HMAC), jamais le code."""

    __tablename__ = "codes_email"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    but: Mapped[str] = mapped_column(String(20))  # activation | connexion | action
    email: Mapped[str] = mapped_column(String(320))
    empreinte: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    utilise: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
