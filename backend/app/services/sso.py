"""Connexion avec Google ou Microsoft (OpenID Connect, flux « code » avec PKCE).

1. /auth/sso/{fournisseur}/debut : on envoie le navigateur chez Google/Microsoft avec un `state`,
   un `nonce` et un défi PKCE, gardés dans un cookie signé.
2. Google/Microsoft renvoie un code sur /auth/sso/{fournisseur}/retour : on l'échange contre un
   ID token, dont on vérifie la signature (clés publiques du fournisseur), l'émetteur,
   le destinataire, l'expiration et le nonce.

Aucun mot de passe Google/Microsoft ne passe par Dicto, et on ne garde que l'identifiant
du compte (« sujet ») et son e-mail.
"""
import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from app.config import settings

DELAI_S = 15
# Transport HTTP remplaçable dans les tests (httpx.MockTransport)
_transport: httpx.BaseTransport | None = None


class SSOImpossible(Exception):
    """Le fournisseur a refusé, ou sa réponse n'est pas valable. Le message est sûr à afficher."""


@dataclass(frozen=True)
class Fournisseur:
    nom: str
    libelle: str
    autorisation: str
    jeton: str
    cles: str

    @property
    def client_id(self) -> str:
        return getattr(settings, f"{self.nom}_client_id")

    @property
    def client_secret(self) -> str:
        return getattr(settings, f"{self.nom}_client_secret")


def _microsoft() -> Fournisseur:
    base = f"https://login.microsoftonline.com/{settings.microsoft_tenant}"
    return Fournisseur(
        "microsoft", "Microsoft", f"{base}/oauth2/v2.0/authorize", f"{base}/oauth2/v2.0/token",
        f"{base}/discovery/v2.0/keys",
    )


GOOGLE = Fournisseur(
    "google", "Google", "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
    "https://www.googleapis.com/oauth2/v3/certs",
)


def fournisseur(nom: str) -> Fournisseur | None:
    f = {"google": GOOGLE, "microsoft": _microsoft()}.get(nom)
    return f if f and f.client_id and f.client_secret else None


def fournisseurs_actifs() -> list[dict]:
    return [{"nom": n, "libelle": f.libelle} for n in ("google", "microsoft") if (f := fournisseur(n))]


def url_retour(f: Fournisseur) -> str:
    """Adresse de retour, à déclarer à l'identique chez Google / Microsoft."""
    return f"{settings.frontend_url}/api/auth/sso/{f.nom}/retour"


# ---------- Étape 1 : envoi chez le fournisseur ----------

def nouvelle_demande() -> dict:
    verifieur = secrets.token_urlsafe(48)
    return {"state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24), "verifieur": verifieur}


def url_autorisation(f: Fournisseur, demande: dict) -> str:
    defi = base64.urlsafe_b64encode(hashlib.sha256(demande["verifieur"].encode()).digest()).rstrip(b"=").decode()
    params = {
        "client_id": f.client_id,
        "redirect_uri": url_retour(f),
        "response_type": "code",
        "scope": "openid email profile",
        "state": demande["state"],
        "nonce": demande["nonce"],
        "code_challenge": defi,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{f.autorisation}?{urlencode(params)}"


# ---------- Étape 2 : retour du fournisseur ----------

@dataclass
class Identite:
    fournisseur: str
    sujet: str  # identifiant stable du compte chez le fournisseur
    email: str | None
    email_verifie: bool
    nom: str | None


def _post(url: str, data: dict) -> dict:
    try:
        with httpx.Client(transport=_transport, timeout=DELAI_S) as client:
            r = client.post(url, data=data, headers={"Accept": "application/json"})
    except httpx.HTTPError:
        raise SSOImpossible("Le service de connexion ne répond pas. Réessayez.")
    if r.status_code != 200:
        raise SSOImpossible("La connexion a été refusée. Réessayez.")
    return r.json()


_cache_cles: dict[str, tuple[float, dict]] = {}


def _cle_publique(f: Fournisseur, kid: str):
    """Clés publiques du fournisseur (JWKS), gardées une heure, rechargées si la clé est inconnue."""
    cache = _cache_cles.get(f.cles)
    if cache is None or time.time() - cache[0] > 3600 or kid not in cache[1]:
        try:
            with httpx.Client(transport=_transport, timeout=DELAI_S) as client:
                r = client.get(f.cles)
            cles = {k["kid"]: k for k in r.json().get("keys", []) if "kid" in k}
        except (httpx.HTTPError, ValueError):
            raise SSOImpossible("Le service de connexion ne répond pas. Réessayez.")
        _cache_cles[f.cles] = (time.time(), cles)
        cache = _cache_cles[f.cles]
    if kid not in cache[1]:
        raise SSOImpossible("Réponse de connexion non valable.")
    return jwt.PyJWK(cache[1][kid]).key


def verifier_id_token(f: Fournisseur, id_token: str, nonce: str) -> dict:
    try:
        entete = jwt.get_unverified_header(id_token)
        cle = _cle_publique(f, entete.get("kid", ""))
        claims = jwt.decode(
            id_token, cle, algorithms=["RS256"], audience=f.client_id,
            options={"verify_iss": False, "require": ["exp", "iat", "iss", "aud", "sub"]}, leeway=60,
        )
    except jwt.PyJWTError:
        raise SSOImpossible("Réponse de connexion non valable.")
    if f.nom == "google":
        emetteur_ok = claims["iss"] in ("https://accounts.google.com", "accounts.google.com")
    else:  # Microsoft : l'émetteur contient l'annuaire (tid) du compte
        emetteur_ok = bool(claims.get("tid")) and claims["iss"] == f"https://login.microsoftonline.com/{claims['tid']}/v2.0"
    if not emetteur_ok or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise SSOImpossible("Réponse de connexion non valable.")
    return claims


def identite(f: Fournisseur, code: str, demande: dict) -> Identite:
    reponse = _post(f.jeton, {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": url_retour(f),
        "client_id": f.client_id,
        "client_secret": f.client_secret,
        "code_verifier": demande["verifieur"],
    })
    if "id_token" not in reponse:
        raise SSOImpossible("Réponse de connexion non valable.")
    c = verifier_id_token(f, reponse["id_token"], demande["nonce"])
    if f.nom == "google":
        email, verifie, sujet = c.get("email"), c.get("email_verified") is True, c["sub"]
    else:
        # Microsoft : l'e-mail n'est pas forcément vérifié (comptes pro). On ne s'en sert jamais pour
        # rattacher à un compte existant ; l'identifiant stable est l'annuaire + l'objet (tid:oid).
        email = c.get("email") or c.get("preferred_username")
        verifie, sujet = False, f"{c['tid']}:{c.get('oid') or c['sub']}"
    email = email.lower() if email and "@" in email else None
    return Identite(f.nom, sujet, email, verifie, c.get("name"))
