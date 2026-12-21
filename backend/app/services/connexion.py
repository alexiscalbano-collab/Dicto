"""Connexion : ouverture de la session (cookie httpOnly), étapes après l'identification (preuve de l'adresse
e-mail, double authentification). Partagé par la connexion par mot de passe, Google / Microsoft, les invitations
et l'inscription. Les routes sont dans app/routers/auth.py et app/routers/sso.py.
"""
from fastapi import BackgroundTasks, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app import security
from app.models import Utilisateur
from app.schemas import ReponseConnexion


def ip(request: Request) -> str:
    return request.client.host if request.client else "inconnue"


def appareil(request: Request) -> str | None:
    return request.headers.get("user-agent")


def connecter(response: Response, request: Request, db: Session, user: Utilisateur) -> ReponseConnexion:
    """Ouvre la session, pose le cookie httpOnly et renvoie aussi le token (pour l'appli mobile / Swagger)."""
    token = security.ouvrir_session(db, user, appareil(request), ip(request))
    security.poser_cookie_session(response, token)
    return ReponseConnexion(etape="complet", access_token=token)


def apres_identification(user: Utilisateur, request: Request, response: Response, db: Session) -> ReponseConnexion:
    """Identité prouvée (mot de passe, Google ou Microsoft) : session ouverte, ou code 2FA demandé d'abord."""
    if user.totp_actif:
        temp = security.creer_token(str(user.id), security.ETAPE_MDP_OK, minutes=10)
        if user.methode_2fa == "email":
            try:
                security.envoyer_code_email(db, user, "connexion", user.email_2fa)
            except HTTPException as e:
                if e.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                    raise  # 429 : un code vient déjà d'être envoyé, il reste valable
            return ReponseConnexion(
                etape="2fa", token_temporaire=temp, methode="email", email_masque=security.masquer_email(user.email_2fa)
            )
        return ReponseConnexion(etape="2fa", token_temporaire=temp, methode="app")
    return connecter(response, request, db, user)


def demande_de_code(user_id: str, email: str) -> ReponseConnexion:
    """Écran « Confirmez votre adresse ». Aussi pour une adresse déjà inscrite (jeton sans compte) : le délai
    avant de pouvoir redemander un code démarre pareil, pour qu'aucune réponse ne trahisse la différence."""
    security.limiteur_renvoi.echec(user_id)
    return ReponseConnexion(
        etape="email",
        token_temporaire=security.creer_token(user_id, security.ETAPE_EMAIL_A_VERIFIER, minutes=30),
        email_masque=security.masquer_email(email),
    )


def demander_verification(user: Utilisateur, db: Session, taches: BackgroundTasks | None = None) -> ReponseConnexion:
    """Envoie le code qui prouve l'adresse ; la session ne s'ouvrira qu'avec lui."""
    try:
        security.envoyer_code_email(db, user, security.BUT_INSCRIPTION, user.email, taches)
    except HTTPException as e:
        if e.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
            raise  # 429 : un code vient d'être envoyé, il reste valable
    return demande_de_code(str(user.id), user.email)


def identifie(user: Utilisateur, request: Request, response: Response, db: Session) -> ReponseConnexion:
    """Mot de passe, Google ou Microsoft OK : d'abord la preuve de l'adresse si elle manque, puis la 2FA."""
    if user.email_verifie_le is None:
        return demander_verification(user, db)
    return apres_identification(user, request, response, db)
