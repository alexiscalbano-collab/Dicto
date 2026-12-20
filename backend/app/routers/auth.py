import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import security
from app.db import get_db
from app.models import Entreprise, SessionAppareil, Utilisateur
from app.services import email as email_service
from app.schemas import (
    Activation2FA,
    Code2FA,
    CodeSeul,
    CompteLie,
    Desactivation2FA,
    EmailSeul,
    Inscription,
    Moi,
    MotDePasseOublie,
    NouveauMotDePasse,
    Reinitialisation,
    ReponseConnexion,
    SessionOut,
    TokenTemporaire,
)

router = APIRouter(prefix="/auth", tags=["Sécurité"])

ERREUR_IDENTIFIANTS = "E-mail ou mot de passe incorrect"


def _ip(request: Request) -> str:
    return request.client.host if request.client else "inconnue"


def _appareil(request: Request) -> str | None:
    return request.headers.get("user-agent")


def _connecte(response: Response, request: Request, db: Session, user: Utilisateur) -> ReponseConnexion:
    """Ouvre la session, pose le cookie httpOnly et renvoie aussi le token (pour l'appli mobile / Swagger)."""
    token = security.ouvrir_session(db, user, _appareil(request), _ip(request))
    security.poser_cookie_session(response, token)
    return ReponseConnexion(etape="complet", access_token=token)


# ---------- Inscription / connexion ----------


def demande_de_code(user_id: str, email: str) -> ReponseConnexion:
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


@router.post("/inscription", response_model=ReponseConnexion, status_code=201)
def inscription(data: Inscription, request: Request, taches: BackgroundTasks, db: Session = Depends(get_db)):
    """Crée l'entreprise et le compte patron, puis envoie un code : le compte s'active avec ce code.

    Réponse identique que l'adresse soit libre ou déjà inscrite (rien ne révèle qui a un compte), et l'e-mail
    part après la réponse. Un compte jamais confirmé avec la même adresse est remplacé : il ne bloque pas
    le vrai titulaire."""
    security.limiteur_inscriptions.verifier(_ip(request))
    security.limiteur_inscriptions.echec(_ip(request))  # chaque inscription compte, réussie ou non
    if not data.accepte_conditions:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, security.CONDITIONS_A_ACCEPTER)
    email = data.email.lower()
    mot_de_passe = security.hasher_mot_de_passe(data.mot_de_passe)  # dans tous les cas : même durée
    existant = db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    if existant is not None and security.compte_en_attente(existant):
        db.delete(existant.entreprise)
        db.flush()
        existant = None
    if existant is not None:
        return demande_de_code(str(uuid.uuid4()), email)  # adresse déjà inscrite : aucun code ne marchera
    entreprise = Entreprise(nom=data.entreprise, metier=data.metier)
    user = Utilisateur(entreprise=entreprise, email=email, mot_de_passe=mot_de_passe, role="patron")
    security.enregistrer_acceptation(user, data.accepte_conditions)
    db.add_all([entreprise, user])
    db.commit()
    return demander_verification(user, db, taches)


@router.post("/email/verifier", response_model=ReponseConnexion)
def verifier_email(data: Code2FA, request: Request, response: Response, db: Session = Depends(get_db)):
    """Code reçu par e-mail : l'adresse est prouvée, le compte s'active, la connexion continue (2FA éventuelle)."""
    payload = security.lire_token(data.token_temporaire)
    if payload.get("etape") != security.ETAPE_EMAIL_A_VERIFIER:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token non valide pour cette étape")
    cles = (f"email-code:{payload['sub']}", f"ip:{_ip(request)}")
    security.limiteur.verifier(*cles)
    user = db.get(Utilisateur, uuid.UUID(payload["sub"]))
    if user is None or security.verifier_code_email(db, user, security.BUT_INSCRIPTION, data.code) is None:
        security.limiteur.echec(*cles)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code incorrect ou expiré")
    security.limiteur.reussite(*cles)
    security.marquer_email_verifie(user)
    db.commit()
    if security.est_admin(user):
        from app.routers.admin import offrir_aux_admins  # import ici : admin importe déjà ce module
        offrir_aux_admins(db)
    return apres_identification(user, request, response, db)


@router.post("/email/renvoyer")
def renvoyer_code_inscription(data: TokenTemporaire, request: Request, db: Session = Depends(get_db)):
    """Nouveau code de confirmation (au plus un toutes les 30 secondes). Même réponse pour une adresse déjà inscrite."""
    payload = security.lire_token(data.token_temporaire)
    if payload.get("etape") != security.ETAPE_EMAIL_A_VERIFIER:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token non valide pour cette étape")
    user = db.get(Utilisateur, uuid.UUID(payload["sub"]))
    if user is not None and user.email_verifie_le is None:
        security.envoyer_code_email(db, user, security.BUT_INSCRIPTION, user.email)
    return {"ok": True}


@router.post("/connexion", response_model=ReponseConnexion)
def connexion(
    request: Request, response: Response, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    """Étape 1 : e-mail + mot de passe.

    - 2FA inactive → token complet.
    - 2FA active → token temporaire (5 min) à échanger sur /auth/verification.
    """
    email = form.username.lower()
    cles = (f"email:{email}", f"ip:{_ip(request)}")
    security.limiteur.verifier(*cles)

    user = db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    if not security.verifier_mot_de_passe(form.password, user.mot_de_passe if user else None):
        security.limiteur.echec(*cles)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, ERREUR_IDENTIFIANTS)

    security.limiteur.reussite(*cles)
    return identifie(user, request, response, db)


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
    return _connecte(response, request, db, user)


@router.post("/verification", response_model=ReponseConnexion)
def verification_2fa(data: Code2FA, request: Request, response: Response, db: Session = Depends(get_db)):
    """Étape 2 : code à 6 chiffres (appli d'authentification ou e-mail) → token complet."""
    payload = security.lire_token(data.token_temporaire)
    if payload.get("etape") != security.ETAPE_MDP_OK:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token non valide pour cette étape")

    user = db.get(Utilisateur, uuid.UUID(payload["sub"]))
    cles = (f"2fa:{payload['sub']}", f"ip:{_ip(request)}")
    security.limiteur.verifier(*cles)
    if user is None or not security.verifier_second_facteur(db, user, data.code, but_email="connexion"):
        security.limiteur.echec(*cles)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Code incorrect")

    security.limiteur.reussite(*cles, f"email:{user.email}")
    return _connecte(response, request, db, user)


@router.post("/verification/renvoyer")
def renvoyer_code(data: TokenTemporaire, request: Request, db: Session = Depends(get_db)):
    """Renvoie le code de connexion par e-mail (au plus une fois toutes les 30 secondes)."""
    payload = security.lire_token(data.token_temporaire)
    if payload.get("etape") != security.ETAPE_MDP_OK:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token non valide pour cette étape")
    user = db.get(Utilisateur, uuid.UUID(payload["sub"]))
    if user is None or user.methode_2fa != "email":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ce compte n'utilise pas la vérification par e-mail")
    security.envoyer_code_email(db, user, "connexion", user.email_2fa)
    return {"email_masque": security.masquer_email(user.email_2fa)}


@router.post("/deconnexion")
def deconnexion(response: Response, ctx=Depends(security.contexte_courant), db: Session = Depends(get_db)):
    """Déconnecte cet appareil uniquement."""
    _, session = ctx
    session.revoquee = True
    db.commit()
    security.effacer_cookie_session(response)
    return {"ok": True}


@router.get("/moi", response_model=Moi)
def moi(user: Utilisateur = Depends(security.utilisateur_courant)):
    return Moi(
        id=user.id,
        email=user.email,
        role=user.role,
        entreprise=user.entreprise.nom,
        totp_actif=user.totp_actif,
        methode_2fa=user.methode_2fa if user.totp_actif else None,
        email_2fa=security.masquer_email(user.email_2fa) if user.totp_actif else None,
        metier=user.entreprise.metier or "batiment",
        metier_a_choisir=user.entreprise.metier is None and user.role == "patron",
        a_mot_de_passe=user.mot_de_passe is not None,
        comptes_lies=[CompteLie(fournisseur=i.fournisseur, email=i.email) for i in user.identites],
        admin=security.est_admin(user),
        formule=user.entreprise.formule or "decouverte",
        formule_offerte=bool(user.entreprise.formule_offerte),
    )


@router.post("/mot-de-passe-oublie")
def mot_de_passe_oublie(data: MotDePasseOublie, request: Request, db: Session = Depends(get_db)):
    """Envoie un lien de réinitialisation. Même réponse que l'adresse ait un compte ou non."""
    email = data.email.lower()
    cles = (f"oubli:{email}", f"oubli-ip:{_ip(request)}")
    security.limiteur.verifier(*cles)
    security.limiteur.echec(*cles)  # chaque demande compte : 5 par quart d'heure au plus
    user = db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    if user is not None:
        try:
            security.envoyer_lien_reinitialisation(db, user)
        except email_service.EnvoiImpossible:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "L'e-mail n'a pas pu partir. Réessayez dans un instant.")
    return {"ok": True}


@router.post("/reinitialiser")
def reinitialiser(data: Reinitialisation, request: Request, db: Session = Depends(get_db)):
    """Nouveau mot de passe depuis le lien reçu. Déconnecte tous les appareils, sans ouvrir de session :
    la connexion se fait ensuite normalement (avec la double authentification si elle est active)."""
    cle = f"reinit-ip:{_ip(request)}"
    security.limiteur.verifier(cle)
    user = security.utiliser_lien_reinitialisation(db, data.jeton)
    if user is None:
        security.limiteur.echec(cle)
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien expiré ou déjà utilisé. Refaites une demande.")
    user.mot_de_passe = security.hasher_mot_de_passe(data.mot_de_passe)
    security.marquer_email_verifie(user)  # le lien est arrivé dans sa boîte : l'adresse est prouvée
    db.execute(update(SessionAppareil).where(SessionAppareil.utilisateur_id == user.id).values(revoquee=True))
    db.commit()
    security.limiteur.reussite(f"email:{user.email}")
    return {"ok": True}


@router.post("/mot-de-passe")
def definir_mot_de_passe(
    data: NouveauMotDePasse, request: Request, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)
):
    """Définit le mot de passe d'un compte créé avec Google / Microsoft, ou le change (mot de passe actuel exigé)."""
    if user.mot_de_passe is not None:
        cles = (f"mdp:{user.id}", f"ip:{_ip(request)}")
        security.limiteur.verifier(*cles)
        if not security.verifier_mot_de_passe(data.mot_de_passe_actuel or "", user.mot_de_passe):
            security.limiteur.echec(*cles)
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect")
        security.limiteur.reussite(*cles)
    user.mot_de_passe = security.hasher_mot_de_passe(data.mot_de_passe)
    db.commit()
    return {"ok": True}


# ---------- Double authentification ----------

@router.post("/2fa/activer", response_model=Activation2FA)
def activer_2fa(user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Génère un secret. L'appli l'affiche en QR code, puis l'utilisateur confirme avec un code."""
    if user.totp_actif:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Double authentification déjà active")
    secret = security.nouveau_secret_totp()
    user.totp_secret = security.chiffrer(secret)
    db.commit()
    return Activation2FA(secret=secret, otpauth_uri=security.uri_totp(secret, user.email))


@router.post("/2fa/confirmer")
def confirmer_2fa(data: CodeSeul, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    if not security.verifier_code_totp(user.totp_secret, data.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code incorrect")
    user.totp_actif = True
    user.methode_2fa = "app"
    user.email_2fa = None
    db.commit()
    return {"totp_actif": True, "methode": "app"}


@router.post("/2fa/email/activer")
def activer_2fa_email(data: EmailSeul, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Envoie un code à l'adresse choisie. La vérification par e-mail n'est active qu'après confirmation du code."""
    if user.totp_actif:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Double authentification déjà active")
    email = data.email.lower()
    security.envoyer_code_email(db, user, "activation", email)
    return {"email_masque": security.masquer_email(email)}


@router.post("/2fa/email/confirmer")
def confirmer_2fa_email(data: CodeSeul, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    code = security.verifier_code_email(db, user, "activation", data.code)
    if code is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code incorrect ou expiré")
    user.totp_actif = True
    user.methode_2fa = "email"
    user.email_2fa = code.email
    user.totp_secret = None
    db.commit()
    return {"totp_actif": True, "methode": "email"}


@router.post("/2fa/code-email")
def envoyer_code_action(user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Envoie un code pour confirmer une action sensible (ex. désactiver la 2FA par e-mail)."""
    if user.methode_2fa != "email":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ce compte n'utilise pas la vérification par e-mail")
    security.envoyer_code_email(db, user, "action", user.email_2fa)
    return {"email_masque": security.masquer_email(user.email_2fa)}


@router.post("/2fa/desactiver")
def desactiver_2fa(data: Desactivation2FA, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Demande le mot de passe ET un code, pour qu'un téléphone volé et déverrouillé ne suffise pas."""
    if user.mot_de_passe is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, security.SANS_MOT_DE_PASSE)
    if not security.verifier_mot_de_passe(data.mot_de_passe, user.mot_de_passe) or not security.verifier_second_facteur(
        db, user, data.code, but_email="action"
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe ou code incorrect")
    user.totp_actif = False
    user.totp_secret = None
    user.methode_2fa = None
    user.email_2fa = None
    db.commit()
    return {"totp_actif": False}


# ---------- Sessions / appareils connectés ----------

@router.get("/sessions", response_model=list[SessionOut])
def lister_sessions(ctx=Depends(security.contexte_courant), db: Session = Depends(get_db)):
    user, actuelle = ctx
    sessions = db.scalars(
        select(SessionAppareil)
        .where(SessionAppareil.utilisateur_id == user.id, SessionAppareil.revoquee.is_(False))
        .order_by(SessionAppareil.derniere_activite.desc())
    )
    return [
        SessionOut(id=s.id, appareil=s.appareil, ip=s.ip, derniere_activite=s.derniere_activite, actuelle=s.id == actuelle.id)
        for s in sessions
    ]


@router.post("/sessions/{session_id}/revoquer")
def revoquer_session(session_id: uuid.UUID, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    s = db.get(SessionAppareil, session_id)
    if s is None or s.utilisateur_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    s.revoquee = True
    db.commit()
    return {"ok": True}


@router.post("/sessions/revoquer-tout")
def revoquer_tout(response: Response, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Bouton « Déconnecter tous les appareils » (y compris celui-ci)."""
    db.execute(update(SessionAppareil).where(SessionAppareil.utilisateur_id == user.id).values(revoquee=True))
    db.commit()
    security.effacer_cookie_session(response)
    return {"ok": True}
