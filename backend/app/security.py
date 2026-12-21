"""Sécurité : hash des mots de passe, JWT, double authentification (TOTP), anti brute-force."""
import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import CodeEmail, SessionAppareil, Utilisateur
from app.services import email as email_service

_hasher = PasswordHasher()
# Hash factice : on vérifie quand même un mot de passe quand l'e-mail n'existe pas,
# pour que le temps de réponse ne révèle pas si le compte existe.
_HASH_FACTICE = _hasher.hash("mot-de-passe-factice-pour-timing")

# auto_error=False : le token peut aussi venir du cookie (navigateur)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/connexion", auto_error=False)

ETAPE_MDP_OK = "mdp_ok"
ETAPE_EMAIL_A_VERIFIER = "email_a_verifier"  # compte créé, adresse pas encore prouvée
BUT_INSCRIPTION = "inscription"
SANS_MOT_DE_PASSE = "Votre compte n'a pas encore de mot de passe : définissez-en un dans Sécurité, puis recommencez."
ETAPE_COMPLET = "complet"

# ---------- Cookie de session (navigateur) ----------
# httpOnly : illisible par le JavaScript de la page (protège en cas de faille XSS)
# SameSite=Strict : jamais envoyé depuis un autre site (protège contre le CSRF)
COOKIE_SESSION = "dicto_session"


def poser_cookie_session(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_SESSION,
        token,
        max_age=settings.jwt_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def effacer_cookie_session(response: Response) -> None:
    response.delete_cookie(COOKIE_SESSION, path="/", httponly=True, secure=settings.cookie_secure, samesite="strict")


# ---------- Mots de passe ----------

def hasher_mot_de_passe(mdp: str) -> str:
    return _hasher.hash(mdp)


def verifier_mot_de_passe(mdp: str, hash_: str | None) -> bool:
    try:
        return _hasher.verify(hash_ or _HASH_FACTICE, mdp) and hash_ is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


# ---------- Clés : une par usage, dérivées de la clé maître JWT_SECRET ----------
# Une empreinte faite pour un usage (code e-mail, lien de réinitialisation, invitation, acceptation d'un devis)
# ne vaut jamais pour un autre, et les sessions sont signées avec une clé qui ne sert qu'à elles.

USAGES_CLE = ("jetons", "code-email", "reinitialisation", "invitation", "acceptation")


@lru_cache(maxsize=16)
def _deriver(maitre: str, usage: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"dicto", info=f"dicto/{usage}".encode()).derive(maitre.encode())


def cle(usage: str) -> bytes:
    if usage not in USAGES_CLE:
        raise ValueError(f"Usage de clé inconnu : {usage}")
    return _deriver(settings.jwt_secret, usage)


def empreinte(usage: str, ident: uuid.UUID, secret: str) -> str:
    """Empreinte d'un code ou d'un lien envoyé (seule l'empreinte est gardée en base)."""
    return hmac.new(cle(usage), f"{ident}:{secret}".encode(), hashlib.sha256).hexdigest()


# ---------- JWT ----------

def creer_token(sub: str, etape: str, sid: str | None = None, minutes: int | None = None) -> str:
    maintenant = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "etape": etape,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=minutes or settings.jwt_expire_minutes),
    }
    if sid:
        payload["sid"] = sid
    return jwt.encode(payload, cle("jetons"), algorithm="HS256")


def lire_token(token: str) -> dict:
    try:
        return jwt.decode(token, cle("jetons"), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée ou invalide")


def ouvrir_session(db: Session, user: Utilisateur, appareil: str | None, ip: str | None) -> str:
    """Crée une session (appareil connecté) et renvoie un token complet lié à elle."""
    s = SessionAppareil(utilisateur_id=user.id, appareil=(appareil or "")[:300] or None, ip=ip)
    db.add(s)
    db.commit()
    return creer_token(str(user.id), ETAPE_COMPLET, sid=str(s.id))


def contexte_courant(
    request: Request, token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> tuple[Utilisateur, SessionAppareil]:
    # En-tête Authorization (appli, tests, Swagger) en priorité, sinon cookie (navigateur)
    token = token or request.cookies.get(COOKIE_SESSION)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Non connecté")
    data = lire_token(token)
    if data.get("etape") != ETAPE_COMPLET or "sid" not in data:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Double authentification requise")
    session = db.get(SessionAppareil, uuid.UUID(data["sid"]))
    if session is None or session.revoquee or str(session.utilisateur_id) != data["sub"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session déconnectée")
    user = session.utilisateur
    if user.entreprise.suspendue_le and not est_admin(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ce compte est suspendu. Écrivez au support de Dicto.")
    session.derniere_activite = datetime.now(timezone.utc)
    db.commit()
    return user, session


def utilisateur_courant(ctx: tuple[Utilisateur, SessionAppareil] = Depends(contexte_courant)) -> Utilisateur:
    return ctx[0]


def emails_admin() -> set[str]:
    return {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}


def est_admin(user: Utilisateur) -> bool:
    """Administrateur de Dicto : son adresse est dans ADMIN_EMAILS (fichier .env du serveur), et prouvée.
    Sans la preuve, quelqu'un pourrait s'inscrire avec l'adresse de l'administrateur avant lui."""
    return user.email_verifie_le is not None and user.email.lower() in emails_admin()


def marquer_email_verifie(user: Utilisateur) -> None:
    if user.email_verifie_le is None:
        user.email_verifie_le = datetime.now(timezone.utc)


def compte_en_attente(user: Utilisateur) -> bool:
    """Compte jamais confirmé, seul dans une entreprise vide : personne n'a pu s'y connecter ni rien y mettre.
    Il peut être remplacé par le vrai titulaire de l'adresse (inscription, Google, invitation)."""
    e = user.entreprise
    return (
        user.email_verifie_le is None and user.role == "patron" and len(e.utilisateurs) == 1
        and not e.documents and not e.devis and not e.factures
    )


def exiger_admin(user: Utilisateur = Depends(utilisateur_courant)) -> Utilisateur:
    """L'espace d'administration exige en plus la double authentification : c'est le compte le plus sensible."""
    if not est_admin(user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")  # ne pas révéler que l'espace existe
    if not user.totp_actif:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Activez la double authentification pour accéder à l'administration.")
    return user


def exiger_patron(user: Utilisateur = Depends(utilisateur_courant)) -> Utilisateur:
    if user.role != "patron":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé au patron")
    return user


# ---------- Chiffrement des données sensibles en base ----------

def _fernet() -> Fernet:
    if not settings.data_encryption_key:
        raise RuntimeError("DATA_ENCRYPTION_KEY manquante dans le .env")
    return Fernet(settings.data_encryption_key.encode())


def chiffrer(texte: str) -> str:
    return _fernet().encrypt(texte.encode()).decode()


def dechiffrer(texte: str | None) -> str | None:
    if not texte:
        return None
    try:
        return _fernet().decrypt(texte.encode()).decode()
    except InvalidToken:
        return None


# ---------- Isolation des données par entreprise ----------

def verifier_appartenance(obj, user: Utilisateur) -> None:
    """À appeler sur TOUT objet chargé par id (document, devis...).

    Renvoie 404 (et pas 403) si l'objet appartient à une autre entreprise,
    pour ne même pas révéler qu'il existe.
    """
    if obj is None or getattr(obj, "entreprise_id", None) != user.entreprise_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")


# ---------- Double authentification (TOTP) ----------
# Le secret est stocké CHIFFRÉ dans utilisateurs.totp_secret.

def nouveau_secret_totp() -> str:
    return pyotp.random_base32()


def uri_totp(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Dicto")


def verifier_code_totp(secret_chiffre: str | None, code: str) -> bool:
    secret = dechiffrer(secret_chiffre)
    return bool(secret) and pyotp.TOTP(secret).verify(code, valid_window=1)


# ---------- Codes par e-mail ----------

CODE_EMAIL_VALIDITE_MIN = 10
CODE_EMAIL_MAX_TENTATIVES = 5
CODE_EMAIL_DELAI_RENVOI_S = 30


def _utc(dt: datetime) -> datetime:
    # SQLite renvoie des dates sans fuseau
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def masquer_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    nom, domaine = email.split("@", 1)
    return f"{nom[:1]}***@{domaine}"


def envoyer_code_email(db: Session, user: Utilisateur, but: str, email: str, taches: BackgroundTasks | None = None) -> None:
    """Génère un code à 6 chiffres, en garde l'empreinte et l'envoie. Les anciens codes du même but sont annulés.
    Avec `taches`, l'e-mail part après la réponse : sa durée ne trahit rien (inscription)."""
    maintenant = datetime.now(timezone.utc)
    dernier = db.scalar(
        select(CodeEmail)
        .where(CodeEmail.utilisateur_id == user.id, CodeEmail.but == but)
        .order_by(CodeEmail.created_at.desc())
    )
    if dernier and (maintenant - _utc(dernier.created_at)).total_seconds() < CODE_EMAIL_DELAI_RENVOI_S:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, ATTENDRE_AVANT_NOUVEAU_CODE)

    db.execute(
        update(CodeEmail)
        .where(CodeEmail.utilisateur_id == user.id, CodeEmail.but == but, CodeEmail.utilise.is_(False))
        .values(utilise=True)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        CodeEmail(
            utilisateur_id=user.id,
            but=but,
            email=email,
            empreinte=empreinte("code-email", user.id, code),
            expire_le=maintenant + timedelta(minutes=CODE_EMAIL_VALIDITE_MIN),
            created_at=maintenant,
        )
    )
    db.commit()
    if taches is not None:
        taches.add_task(email_service.envoyer_code, email, code, but)
    else:
        email_service.envoyer_code(email, code, but)


def verifier_code_email(db: Session, user: Utilisateur, but: str, code: str) -> CodeEmail | None:
    """Renvoie le code utilisé s'il est bon (et le marque comme utilisé), sinon None."""
    c = db.scalar(
        select(CodeEmail)
        .where(CodeEmail.utilisateur_id == user.id, CodeEmail.but == but, CodeEmail.utilise.is_(False))
        .order_by(CodeEmail.created_at.desc())
    )
    if c is None or _utc(c.expire_le) < datetime.now(timezone.utc) or c.tentatives >= CODE_EMAIL_MAX_TENTATIVES:
        return None
    if hmac.compare_digest(c.empreinte, empreinte("code-email", user.id, code)):
        c.utilise = True
        db.commit()
        return c
    c.tentatives += 1
    db.commit()
    return None


def verifier_second_facteur(db: Session, user: Utilisateur, code: str, but_email: str) -> bool:
    """Vérifie un code selon la méthode choisie par l'utilisateur (appli ou e-mail)."""
    if user.methode_2fa == "email":
        return verifier_code_email(db, user, but_email, code) is not None
    return verifier_code_totp(user.totp_secret, code)


# ---------- Conditions générales ----------

CONDITIONS_A_ACCEPTER = "Pour créer un compte, acceptez les conditions générales et la politique de confidentialité."


def enregistrer_acceptation(user: Utilisateur, accepte: bool) -> None:
    if not accepte:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CONDITIONS_A_ACCEPTER)
    user.conditions_acceptees_le = datetime.now(timezone.utc)
    user.conditions_version = settings.conditions_version


# ---------- Mot de passe oublié ----------

REINITIALISATION_VALIDITE_MIN = 30
BUT_REINITIALISATION = "reinitialisation"


def envoyer_lien_reinitialisation(db: Session, user: Utilisateur) -> None:
    """Lien à usage unique vers la page « nouveau mot de passe ». Seule l'empreinte du secret est gardée."""
    maintenant = datetime.now(timezone.utc)
    dernier = db.scalar(
        select(CodeEmail)
        .where(CodeEmail.utilisateur_id == user.id, CodeEmail.but == BUT_REINITIALISATION)
        .order_by(CodeEmail.created_at.desc())
    )
    if dernier and (maintenant - _utc(dernier.created_at)).total_seconds() < CODE_EMAIL_DELAI_RENVOI_S:
        return  # pas d'erreur visible : la réponse doit rester la même que pour un e-mail inconnu
    db.execute(
        update(CodeEmail)
        .where(CodeEmail.utilisateur_id == user.id, CodeEmail.but == BUT_REINITIALISATION, CodeEmail.utilise.is_(False))
        .values(utilise=True)
    )
    secret = secrets.token_urlsafe(32)
    lien = CodeEmail(
        id=uuid.uuid4(),
        utilisateur_id=user.id,
        but=BUT_REINITIALISATION,
        email=user.email,
        empreinte=empreinte("reinitialisation", user.id, secret),
        expire_le=maintenant + timedelta(minutes=REINITIALISATION_VALIDITE_MIN),
        created_at=maintenant,
    )
    db.add(lien)
    db.commit()
    # Dans le # de l'adresse : jamais envoyé aux serveurs ni écrit dans leurs journaux
    email_service.envoyer_lien_reinitialisation(
        user.email, f"{settings.frontend_url}/reinitialisation#jeton={lien.id}.{secret}"
    )


def utiliser_lien_reinitialisation(db: Session, jeton: str) -> Utilisateur | None:
    """Renvoie le compte si le lien est valable (et le marque comme utilisé), sinon None."""
    try:
        id_lien, secret = jeton.split(".", 1)
        lien = db.get(CodeEmail, uuid.UUID(id_lien))
    except ValueError:
        return None
    if (
        lien is None or lien.but != BUT_REINITIALISATION or lien.utilise
        or _utc(lien.expire_le) < datetime.now(timezone.utc)
        or not hmac.compare_digest(lien.empreinte, empreinte("reinitialisation", lien.utilisateur_id, secret))
    ):
        return None
    lien.utilise = True
    return db.get(Utilisateur, lien.utilisateur_id)


# ---------- Anti brute-force ----------

class LimiteurTentatives:
    """Bloque après `max_echecs` échecs en `fenetre` secondes pour une même clé (e-mail ou IP).

    En mémoire : suffisant pour un seul serveur, mais remis à zéro à chaque redémarrage de l'API.
    Avec plusieurs instances, passer sur Redis.
    """

    PURGE_TOUS_LES = 200  # échecs enregistrés entre deux nettoyages complets

    def __init__(self, max_echecs: int = 5, fenetre: int = 15 * 60):
        self.max_echecs = max_echecs
        self.fenetre = fenetre
        self._echecs: dict[str, deque[float]] = defaultdict(deque)
        self._depuis_purge = 0

    def _recents(self, cle: str) -> int:
        """Nombre d'échecs encore dans la fenêtre ; une clé sans échec récent est retirée."""
        q = self._echecs.get(cle)
        if q is None:
            return 0
        limite = time.monotonic() - self.fenetre
        while q and q[0] < limite:
            q.popleft()
        if not q:
            del self._echecs[cle]
        return len(q)

    def _purger(self) -> None:
        """Retire les clés (IP, e-mails) dont tous les échecs sont expirés : la mémoire ne grossit pas."""
        for cle in list(self._echecs):
            self._recents(cle)
        self._depuis_purge = 0

    def verifier(self, *cles: str) -> None:
        for cle in cles:
            if self._recents(cle) >= self.max_echecs:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Trop de tentatives, réessayez dans 15 minutes")

    def echec(self, *cles: str) -> None:
        self._depuis_purge += 1
        if self._depuis_purge >= self.PURGE_TOUS_LES:
            self._purger()
        for cle in cles:
            self._echecs[cle].append(time.monotonic())

    def disponible(self, cle: str) -> bool:
        """Comme verifier(), sans erreur : pour limiter un envoi sans rien laisser paraître."""
        return self._recents(cle) < self.max_echecs

    def reussite(self, *cles: str) -> None:
        for cle in cles:
            self._echecs.pop(cle, None)


limiteur = LimiteurTentatives()
limiteur_inscriptions = LimiteurTentatives(max_echecs=20, fenetre=60 * 60)  # 20 comptes par IP et par heure
limiteur_avis_compte = LimiteurTentatives(max_echecs=1, fenetre=60 * 60)  # 1 « compte déjà existant » par adresse et par heure
# Renvoi du code de confirmation : 30 s d'attente par jeton, que l'adresse soit libre ou déjà inscrite (même réponse)
limiteur_renvoi = LimiteurTentatives(max_echecs=1, fenetre=30)
ATTENDRE_AVANT_NOUVEAU_CODE = "Patientez 30 secondes avant de redemander un code"
