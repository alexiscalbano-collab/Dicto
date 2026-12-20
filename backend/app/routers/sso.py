"""Connexion avec Google ou Microsoft. Détails du protocole : app/services/sso.py.

Le retour du fournisseur arrive par une redirection du navigateur : l'API ne pose pas la session
à ce moment-là. Elle renvoie vers /connexion avec un jeton à usage unique (valable 2 minutes),
dans le fragment d'URL (#), qui n'est jamais envoyé aux serveurs ni dans les journaux.
La page l'échange ensuite contre la session, avec la double authentification si elle est active.
"""
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import security
from app.config import settings
from app.db import get_db
from app.models import Entreprise, IdentiteExterne, Utilisateur
from app.schemas import InscriptionSSO, JetonSSO, ReponseConnexion
from app.services import sso
from app.services.connexion import identifie, ip

router = APIRouter(prefix="/auth/sso", tags=["Sécurité"])

COOKIE_DEMANDE = "dicto_sso"
ETAPE_DEMANDE = "sso_demande"
ETAPE_CONNEXION = "sso_connexion"
ETAPE_INSCRIPTION = "sso_inscription"

# Jetons déjà utilisés (usage unique). En mémoire : suffisant pour un seul serveur.
_utilises: dict[str, float] = {}


def _jeton(etape: str, minutes: int, **donnees) -> str:
    maintenant = datetime.now(timezone.utc)
    payload = {"etape": etape, "jti": secrets.token_urlsafe(16), "iat": maintenant,
               "exp": maintenant + timedelta(minutes=minutes), **donnees}
    return jwt.encode(payload, security.cle("jetons"), algorithm="HS256")


def _lire(jeton: str, etape: str) -> dict:
    try:
        donnees = security.lire_token(jeton)
    except HTTPException:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien de connexion expiré. Recommencez.")
    if donnees.get("etape") != etape:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien de connexion non valable. Recommencez.")
    return donnees


def _consommer(donnees: dict) -> None:
    maintenant = time.time()
    for jti, fin in list(_utilises.items()):
        if fin < maintenant:
            del _utilises[jti]
    if donnees["jti"] in _utilises:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien de connexion déjà utilisé. Recommencez.")
    _utilises[donnees["jti"]] = float(donnees["exp"])


def _fournisseur(nom: str) -> sso.Fournisseur:
    f = sso.fournisseur(nom)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connexion non disponible")
    return f


def _vers(chemin: str) -> RedirectResponse:
    r = RedirectResponse(f"{settings.frontend_url}{chemin}", status_code=status.HTTP_303_SEE_OTHER)
    r.delete_cookie(COOKIE_DEMANDE, path="/", httponly=True, secure=settings.cookie_secure, samesite="lax")
    return r


@router.get("/fournisseurs")
def fournisseurs():
    """Fournisseurs configurés (les boutons absents de cette liste ne s'affichent pas)."""
    return sso.fournisseurs_actifs()


@router.get("/{nom}/debut")
def debut(nom: str, request: Request, mode: str = "connexion", db: Session = Depends(get_db)):
    """Envoie le navigateur chez Google / Microsoft. mode=lier : ajoute ce compte à l'utilisateur connecté."""
    f = _fournisseur(nom)
    utilisateur_id = None
    if mode == "lier":
        utilisateur_id = str(security.contexte_courant(request, None, db)[0].id)
    elif mode != "connexion":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mode inconnu")
    demande = sso.nouvelle_demande()
    reponse = RedirectResponse(sso.url_autorisation(f, demande), status_code=status.HTTP_303_SEE_OTHER)
    # SameSite=Lax : le cookie doit revenir avec la redirection depuis Google / Microsoft
    reponse.set_cookie(
        COOKIE_DEMANDE,
        _jeton(ETAPE_DEMANDE, 10, fournisseur=f.nom, mode=mode, uid=utilisateur_id, **demande),
        max_age=600, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/",
    )
    return reponse


@router.get("/{nom}/retour")
def retour(
    nom: str, request: Request, code: str | None = None, state: str | None = None, error: str | None = None,
    db: Session = Depends(get_db),
):
    f = _fournisseur(nom)
    page_erreur = "/connexion?sso_erreur="
    try:
        demande = _lire(request.cookies.get(COOKIE_DEMANDE, ""), ETAPE_DEMANDE)
    except HTTPException:
        return _vers(page_erreur + "expire")
    if demande["mode"] == "lier":
        page_erreur = "/securite?sso_erreur="
    if error:
        return _vers(page_erreur + "annule")
    if not code or not state or demande["fournisseur"] != f.nom or not secrets.compare_digest(state, demande["state"]):
        return _vers(page_erreur + "invalide")
    try:
        ident = sso.identite(f, code, demande)
    except sso.SSOImpossible:
        return _vers(page_erreur + "invalide")

    lien = db.scalar(select(IdentiteExterne).where(IdentiteExterne.fournisseur == f.nom, IdentiteExterne.sujet == ident.sujet))

    if demande["mode"] == "lier":
        user = db.get(Utilisateur, uuid.UUID(demande["uid"]))
        if user is None:
            return _vers("/connexion?sso_erreur=expire")
        if lien and lien.utilisateur_id != user.id:
            return _vers(page_erreur + "deja_lie")
        if not lien:
            if any(i.fournisseur == f.nom for i in user.identites):
                return _vers(page_erreur + "deja_lie")
            db.add(IdentiteExterne(utilisateur=user, fournisseur=f.nom, sujet=ident.sujet, email=ident.email))
            db.commit()
        return _vers(f"/securite?sso=lie&fournisseur={f.nom}")

    if lien:
        user = lien.utilisateur
        lien.email = ident.email or lien.email
    else:
        existant = db.scalar(select(Utilisateur).where(Utilisateur.email == ident.email)) if ident.email else None
        if existant is not None and ident.email_verifie and security.compte_en_attente(existant):
            # Compte jamais confirmé avec cette adresse (peut-être créé par un autre) : remplacé par le titulaire
            db.delete(existant.entreprise)
            db.commit()
            existant = None
        if existant is not None and ident.email_verifie and existant.email_verifie_le is not None:
            # E-mail vérifié par Google et identique : c'est le même titulaire, on relie les deux
            user = existant
            db.add(IdentiteExterne(utilisateur=user, fournisseur=f.nom, sujet=ident.sujet, email=ident.email))
        elif existant is not None:
            # E-mail non garanti (Microsoft) : jamais de rattachement automatique à un compte existant
            return _vers(page_erreur + "compte_existant")
        elif not ident.email:
            return _vers(page_erreur + "sans_email")
        else:
            jeton = _jeton(ETAPE_INSCRIPTION, 15, fournisseur=f.nom, sujet=ident.sujet, email=ident.email, nom=ident.nom,
                           verifie=bool(ident.email_verifie))
            return _vers(f"/connexion#sso={jeton}")
    db.commit()
    return _vers(f"/connexion#sso={_jeton(ETAPE_CONNEXION, 2, sub=str(user.id))}")


@router.post("/echanger", response_model=ReponseConnexion)
def echanger(data: JetonSSO, request: Request, response: Response, db: Session = Depends(get_db)):
    """Échange le jeton du retour contre la session (ou l'étape 2FA, ou l'étape « nom de l'entreprise »)."""
    security.limiteur.verifier(f"ip:{ip(request)}")
    try:
        donnees = security.lire_token(data.jeton)
    except HTTPException:
        security.limiteur.echec(f"ip:{ip(request)}")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien de connexion expiré. Recommencez.")
    if donnees.get("etape") == ETAPE_INSCRIPTION:
        return ReponseConnexion(etape="inscription", email=donnees["email"])
    donnees = _lire(data.jeton, ETAPE_CONNEXION)
    _consommer(donnees)
    user = db.get(Utilisateur, uuid.UUID(donnees["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Compte introuvable")
    return identifie(user, request, response, db)


@router.post("/inscription", response_model=ReponseConnexion, status_code=201)
def inscription(data: InscriptionSSO, request: Request, response: Response, db: Session = Depends(get_db)):
    """Crée l'entreprise et le compte patron à partir d'un compte Google / Microsoft (sans mot de passe)."""
    donnees = _lire(data.jeton, ETAPE_INSCRIPTION)
    en_attente = db.scalar(select(Utilisateur).where(Utilisateur.email == donnees["email"]))
    if en_attente is not None and donnees.get("verifie") and security.compte_en_attente(en_attente):
        db.delete(en_attente.entreprise)
        db.flush()
    if db.scalar(select(IdentiteExterne).where(
        IdentiteExterne.fournisseur == donnees["fournisseur"], IdentiteExterne.sujet == donnees["sujet"]
    )) or db.scalar(select(Utilisateur).where(Utilisateur.email == donnees["email"])):
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail")
    entreprise = Entreprise(nom=data.entreprise.strip(), metier=data.metier)
    user = Utilisateur(entreprise=entreprise, email=donnees["email"], mot_de_passe=None, role="patron")
    if donnees.get("verifie"):
        security.marquer_email_verifie(user)  # adresse garantie par Google
    security.enregistrer_acceptation(user, data.accepte_conditions)
    _consommer(donnees)
    lien = IdentiteExterne(utilisateur=user, fournisseur=donnees["fournisseur"], sujet=donnees["sujet"], email=donnees["email"])
    db.add_all([entreprise, user, lien])
    db.commit()
    return identifie(user, request, response, db)


@router.delete("/{nom}")
def delier(nom: str, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    lien = next((i for i in user.identites if i.fournisseur == nom), None)
    if lien is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun compte lié")
    if user.mot_de_passe is None and len(user.identites) == 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "C'est votre seul moyen de connexion : définissez d'abord un mot de passe.")
    db.delete(lien)
    db.commit()
    return {"ok": True}
