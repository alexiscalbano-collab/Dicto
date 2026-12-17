"""Connexion avec Google / Microsoft : les deux fournisseurs sont simulés (clés RSA de test)."""
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pyotp
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.config import settings
from app.services import sso

CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(CLE.public_key())), "kid": "cle-test", "alg": "RS256", "use": "sig"}
TID = "11111111-2222-3333-4444-555555555555"


class FauxFournisseur:
    """Répond aux appels de l'API vers Google / Microsoft (échange du code, clés publiques)."""

    def __init__(self):
        self.revendications: dict = {}
        self.nonce = ""
        self.recus: list[dict] = []
        sso._cache_cles.clear()
        sso._transport = httpx.MockTransport(self.repondre)

    def repondre(self, requete: httpx.Request) -> httpx.Response:
        if requete.url.path.endswith(("/certs", "/keys")):
            return httpx.Response(200, json={"keys": [JWK]})
        self.recus.append(dict(parse_qs(requete.content.decode())))
        maintenant = int(time.time())
        claims = {"iat": maintenant, "exp": maintenant + 600, "nonce": self.nonce, **self.revendications}
        return httpx.Response(200, json={"id_token": jwt.encode(claims, CLE, algorithm="RS256", headers={"kid": "cle-test"})})


@pytest.fixture
def fournisseurs(monkeypatch):
    for nom in ("google", "microsoft"):
        monkeypatch.setattr(settings, f"{nom}_client_id", f"id-{nom}")
        monkeypatch.setattr(settings, f"{nom}_client_secret", f"secret-{nom}")
    faux = FauxFournisseur()
    yield faux
    sso._transport = None
    sso._cache_cles.clear()


def google(sub="g-1", email="paul@exemple.fr", verifie=True, **autres):
    return {"iss": "https://accounts.google.com", "aud": "id-google", "sub": sub, "email": email,
            "email_verified": verifie, "name": "Paul", **autres}


def microsoft(oid="m-1", email="paul@exemple.fr", **autres):
    return {"iss": f"https://login.microsoftonline.com/{TID}/v2.0", "aud": "id-microsoft", "sub": "x", "tid": TID,
            "oid": oid, "preferred_username": email, **autres}


def parcours(client, faux, nom, revendications, mode="connexion", **modif):
    """Va chez le fournisseur puis revient. Renvoie l'adresse finale (page du site)."""
    debut = client.get(f"/auth/sso/{nom}/debut", params={"mode": mode}, follow_redirects=False)
    assert debut.status_code == 303
    params = {k: v[0] for k, v in parse_qs(urlparse(debut.headers["location"]).query).items()}
    faux.nonce = modif.get("nonce", params["nonce"])
    faux.revendications = revendications
    retour = client.get(
        f"/auth/sso/{nom}/retour", params={"code": "code-test", "state": modif.get("state", params["state"])},
        follow_redirects=False,
    )
    assert retour.status_code == 303
    return retour.headers["location"], params


def jeton(adresse: str) -> str:
    assert "#sso=" in adresse, adresse
    return adresse.split("#sso=")[1]


def inscrire_mdp(client, email="paul@exemple.fr"):
    r = client.post("/auth/inscription", json={"entreprise": "Plomberie Paul", "email": email,
                                                "mot_de_passe": "motdepasse-solide-123", "accepte_conditions": True})
    assert r.status_code == 201
    client.cookies.clear()


def test_sans_configuration_aucun_bouton(client):
    assert client.get("/auth/sso/fournisseurs").json() == []
    assert client.get("/auth/sso/google/debut", follow_redirects=False).status_code == 404


def test_url_d_autorisation_avec_pkce(client, fournisseurs):
    assert [f["nom"] for f in client.get("/auth/sso/fournisseurs").json()] == ["google", "microsoft"]
    _, params = parcours(client, fournisseurs, "google", google())
    assert params["code_challenge_method"] == "S256"
    assert params["redirect_uri"].endswith("/api/auth/sso/google/retour")
    # le vérifieur PKCE est bien renvoyé à l'échange du code
    assert fournisseurs.recus[0]["code_verifier"][0]


def test_inscription_puis_connexion_avec_google(client, fournisseurs):
    adresse, _ = parcours(client, fournisseurs, "google", google())
    r = client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)})
    assert r.json()["etape"] == "inscription" and r.json()["email"] == "paul@exemple.fr"
    r = client.post("/auth/sso/inscription", json={"jeton": jeton(adresse), "entreprise": "Plomberie Paul", "accepte_conditions": True})
    assert r.status_code == 201 and r.json()["etape"] == "complet"
    moi = client.get("/auth/moi").json()
    assert moi["a_mot_de_passe"] is False
    assert moi["comptes_lies"] == [{"fournisseur": "google", "email": "paul@exemple.fr"}]
    # le même lien d'inscription ne sert qu'une fois
    assert client.post("/auth/sso/inscription", json={"jeton": jeton(adresse), "entreprise": "Autre", "accepte_conditions": True}).status_code == 409

    client.cookies.clear()
    adresse, _ = parcours(client, fournisseurs, "google", google())
    r = client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)})
    assert r.json()["etape"] == "complet"
    assert client.get("/auth/moi").json()["email"] == "paul@exemple.fr"


def test_jeton_de_connexion_a_usage_unique(client, fournisseurs):
    inscrire_mdp(client)
    adresse, _ = parcours(client, fournisseurs, "google", google())
    assert client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).json()["etape"] == "complet"
    assert client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).status_code == 400


def test_google_rattache_un_compte_existant_si_e_mail_verifie(client, fournisseurs):
    inscrire_mdp(client)
    adresse, _ = parcours(client, fournisseurs, "google", google(email="Paul@Exemple.fr"))
    assert client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).json()["etape"] == "complet"
    assert client.get("/auth/moi").json()["comptes_lies"][0]["fournisseur"] == "google"


def test_google_ne_rattache_pas_si_e_mail_non_verifie(client, fournisseurs):
    inscrire_mdp(client)
    adresse, _ = parcours(client, fournisseurs, "google", google(verifie=False))
    assert adresse.endswith("/connexion?sso_erreur=compte_existant")


def test_microsoft_ne_rattache_jamais_par_l_e_mail(client, fournisseurs):
    inscrire_mdp(client)
    adresse, _ = parcours(client, fournisseurs, "microsoft", microsoft())
    assert adresse.endswith("/connexion?sso_erreur=compte_existant")


@pytest.mark.parametrize("modif", [{"nonce": "autre"}, {"state": "autre"}])
def test_nonce_ou_state_faux_refuse(client, fournisseurs, modif):
    adresse, _ = parcours(client, fournisseurs, "google", google(), **modif)
    assert "sso_erreur=invalide" in adresse


@pytest.mark.parametrize("revendications", [
    google(iss="https://pirate.exemple"),
    google(aud="id-d-une-autre-appli"),
    microsoft(iss="https://login.microsoftonline.com/autre/v2.0"),
])
def test_id_token_d_un_autre_emetteur_refuse(client, fournisseurs, revendications):
    nom = "google" if revendications.get("email_verified") is not None else "microsoft"
    adresse, _ = parcours(client, fournisseurs, nom, revendications)
    assert "sso_erreur=invalide" in adresse


def test_signature_falsifiee_refusee(client, fournisseurs):
    autre = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    debut = client.get("/auth/sso/google/debut", follow_redirects=False)
    params = {k: v[0] for k, v in parse_qs(urlparse(debut.headers["location"]).query).items()}
    claims = {**google(), "iat": int(time.time()), "exp": int(time.time()) + 600, "nonce": params["nonce"]}
    faux = jwt.encode(claims, autre, algorithm="RS256", headers={"kid": "cle-test"})
    sso._transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"keys": [JWK]}) if r.url.path.endswith("/certs")
        else httpx.Response(200, json={"id_token": faux})
    )
    retour = client.get("/auth/sso/google/retour", params={"code": "c", "state": params["state"]}, follow_redirects=False)
    assert "sso_erreur=invalide" in retour.headers["location"]


def test_retour_sans_cookie_de_demande(client, fournisseurs):
    r = client.get("/auth/sso/google/retour", params={"code": "c", "state": "s"}, follow_redirects=False)
    assert r.headers["location"].endswith("/connexion?sso_erreur=expire")


def test_la_double_authentification_reste_demandee(client, fournisseurs):
    inscrire_mdp(client)
    client.post("/auth/connexion", data={"username": "paul@exemple.fr", "password": "motdepasse-solide-123"})
    secret = client.post("/auth/2fa/activer").json()["secret"]
    client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()})
    client.cookies.clear()

    adresse, _ = parcours(client, fournisseurs, "google", google())
    r = client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).json()
    assert r["etape"] == "2fa" and r["access_token"] is None
    assert client.get("/auth/moi").status_code == 401


def test_lier_puis_delier_microsoft(client, fournisseurs):
    inscrire_mdp(client)
    client.post("/auth/connexion", data={"username": "paul@exemple.fr", "password": "motdepasse-solide-123"})
    adresse, _ = parcours(client, fournisseurs, "microsoft", microsoft(email="paul@pro.fr"), mode="lier")
    assert "/securite?sso=lie" in adresse
    assert client.get("/auth/moi").json()["comptes_lies"] == [{"fournisseur": "microsoft", "email": "paul@pro.fr"}]

    # le compte Microsoft lié permet ensuite de se connecter
    client.cookies.clear()
    adresse, _ = parcours(client, fournisseurs, "microsoft", microsoft(email="paul@pro.fr"))
    assert client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).json()["etape"] == "complet"

    assert client.delete("/auth/sso/microsoft").status_code == 200
    assert client.get("/auth/moi").json()["comptes_lies"] == []


def test_lier_exige_d_etre_connecte(client, fournisseurs):
    assert client.get("/auth/sso/google/debut", params={"mode": "lier"}, follow_redirects=False).status_code == 401


def test_un_compte_google_ne_peut_pas_servir_a_deux_comptes(client, fournisseurs):
    adresse, _ = parcours(client, fournisseurs, "google", google(email="a@exemple.fr"))
    assert client.post("/auth/sso/inscription", json={"jeton": jeton(adresse), "entreprise": "Entreprise A", "accepte_conditions": True}).status_code == 201
    client.cookies.clear()
    inscrire_mdp(client, "b@exemple.fr")
    client.post("/auth/connexion", data={"username": "b@exemple.fr", "password": "motdepasse-solide-123"})
    adresse, _ = parcours(client, fournisseurs, "google", google(email="a@exemple.fr"), mode="lier")
    assert adresse.endswith("/securite?sso_erreur=deja_lie")


def test_compte_sans_mot_de_passe(client, fournisseurs):
    adresse, _ = parcours(client, fournisseurs, "google", google())
    assert client.post("/auth/sso/inscription", json={"jeton": jeton(adresse), "entreprise": "Plomberie Paul", "accepte_conditions": True}).status_code == 201
    # seul moyen de connexion : on ne peut pas le délier
    assert client.delete("/auth/sso/google").status_code == 400
    # actions qui demandent le mot de passe : il faut d'abord en définir un
    r = client.request("DELETE", "/compte", json={"confirmation": "SUPPRIMER", "mot_de_passe": "x"})
    assert r.status_code == 400 and "définissez" in r.json()["detail"]
    assert client.post("/auth/connexion", data={"username": "paul@exemple.fr", "password": ""}).status_code in (401, 422)

    assert client.post("/auth/mot-de-passe", json={"mot_de_passe": "nouveau-mot-de-passe-1"}).status_code == 200
    assert client.get("/auth/moi").json()["a_mot_de_passe"] is True
    # changer ensuite exige l'ancien
    assert client.post("/auth/mot-de-passe", json={"mot_de_passe": "encore-un-autre-mdp-2"}).status_code == 400
    assert client.post("/auth/mot-de-passe", json={"mot_de_passe": "encore-un-autre-mdp-2",
                                                    "mot_de_passe_actuel": "nouveau-mot-de-passe-1"}).status_code == 200
    assert client.delete("/auth/sso/google").status_code == 200
    client.cookies.clear()
    r = client.post("/auth/connexion", data={"username": "paul@exemple.fr", "password": "encore-un-autre-mdp-2"})
    assert r.json()["etape"] == "complet"
