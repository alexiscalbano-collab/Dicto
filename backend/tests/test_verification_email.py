"""Adresse e-mail prouvée avant d'activer un compte : personne ne réserve l'adresse d'un autre
(ni pour se faire passer pour l'administrateur, ni pour piéger une future connexion Google)."""
import pyotp
from sqlalchemy import func, select

from app import security
from app.config import settings
from app.models import Utilisateur
from tests.conftest import CODES_EMAIL, TestSession
from tests.test_auth import MDP, auth, connecter, creer_compte
from tests.test_sso import fournisseurs, google, jeton, parcours  # noqa: F401 (fixture fournisseurs)

ADRESSE = "paul@exemple.fr"


def inscription(client, email=ADRESSE, mdp=MDP, entreprise="Plomberie Paul"):
    r = client.post("/auth/inscription", json={"entreprise": entreprise, "email": email, "mot_de_passe": mdp,
                                               "accepte_conditions": True})
    assert r.status_code == 201, r.text
    return r.json()


def dernier_code(email=ADRESSE) -> str:
    return [c for dest, c, but in CODES_EMAIL if dest == email and but == "inscription"][-1]


def nb_comptes(email=ADRESSE) -> int:
    with TestSession() as db:
        return db.scalar(select(func.count()).select_from(Utilisateur).where(Utilisateur.email == email))


def test_le_compte_s_active_avec_le_code(client):
    r = inscription(client)
    assert r["etape"] == "email" and r["access_token"] is None and r["email_masque"].startswith("p")
    assert client.get("/auth/moi").status_code == 401  # aucune session avant le code
    assert client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": "000000"}).status_code == 401
    ok = client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": dernier_code()})
    assert ok.status_code == 200 and ok.json()["etape"] == "complet"
    assert client.get("/auth/moi").json()["email"] == ADRESSE
    # Le code ne sert qu'une fois
    assert client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": dernier_code()}).status_code == 401


def test_connexion_sans_adresse_confirmee_redemande_le_code(client):
    inscription(client)
    r = connecter(client, ADRESSE).json()
    assert r["etape"] == "email" and r["access_token"] is None
    ok = client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": dernier_code()})
    assert ok.json()["etape"] == "complet"
    assert connecter(client, ADRESSE).json()["etape"] == "complet"


def test_renvoyer_le_code(client):
    r = inscription(client)
    CODES_EMAIL.clear()
    assert client.post("/auth/email/renvoyer", json={"token_temporaire": r["token_temporaire"]}).status_code == 429  # < 30 s
    assert CODES_EMAIL == []


def test_adresse_deja_inscrite_rien_ne_change_et_rien_ne_fuit(client, monkeypatch):
    from app.services import email as email_service
    avis = []
    monkeypatch.setattr(email_service, "envoyer_compte_existant", lambda dest, site: avis.append(dest))
    creer_compte(client, email=ADRESSE)
    CODES_EMAIL.clear()
    r = inscription(client, mdp="MotDePasseDeLAttaquant1", entreprise="Pirate")
    assert r["etape"] == "email" and CODES_EMAIL == []  # aucun code n'est envoyé : aucun ne peut marcher
    assert client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": "123456"}).status_code == 401
    # Renvoi du code : même délai et même réponse que pour une adresse libre (429 tout de suite, puis 200)
    libre = inscription(client, email="libre@exemple.fr")
    for jeton in (r["token_temporaire"], libre["token_temporaire"]):
        refus = client.post("/auth/email/renvoyer", json={"token_temporaire": jeton})
        assert refus.status_code == 429 and refus.json()["detail"] == "Patientez 30 secondes avant de redemander un code"
    security.limiteur_renvoi._echecs.clear()  # 30 secondes plus tard
    for jeton in (r["token_temporaire"], libre["token_temporaire"]):
        assert client.post("/auth/email/renvoyer", json={"token_temporaire": jeton}).json() == {"ok": True}
    assert nb_comptes() == 1 and connecter(client, ADRESSE, "MotDePasseDeLAttaquant1").status_code == 401
    # Le vrai titulaire est guidé par e-mail (connexion, mot de passe oublié), une fois par heure au plus
    assert avis == [ADRESSE]
    inscription(client, mdp="MotDePasseDeLAttaquant1", entreprise="Pirate")
    assert avis == [ADRESSE]


def test_un_compte_jamais_confirme_ne_bloque_pas_le_vrai_titulaire(client):
    inscription(client, mdp="MotDePasseDeLAttaquant1", entreprise="Pirate")
    r = inscription(client, entreprise="Plomberie Paul")  # le vrai titulaire s'inscrit à son tour
    assert nb_comptes() == 1
    client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": dernier_code()})
    assert client.get("/auth/moi").json()["entreprise"] == "Plomberie Paul"
    assert connecter(client, ADRESSE, "MotDePasseDeLAttaquant1").status_code == 401


def test_google_remplace_un_compte_reserve_par_un_autre(client, fournisseurs):
    """L'attaque décrite : un compte créé avec l'adresse de la victime et le mot de passe de l'attaquant,
    puis la victime se connecte avec Google. Elle obtient un compte neuf ; le mot de passe de l'attaquant ne sert à rien."""
    inscription(client, mdp="MotDePasseDeLAttaquant1", entreprise="Pirate")
    client.cookies.clear()
    adresse, _ = parcours(client, fournisseurs, "google", google(email=ADRESSE))
    r = client.post("/auth/sso/echanger", json={"jeton": jeton(adresse)}).json()
    assert r["etape"] == "inscription"  # pas de rattachement au compte de l'attaquant
    r = client.post("/auth/sso/inscription", json={"jeton": jeton(adresse), "entreprise": "Plomberie Paul", "accepte_conditions": True})
    assert r.status_code == 201 and r.json()["etape"] == "complet"  # adresse garantie par Google : pas de code
    assert nb_comptes() == 1 and client.get("/auth/moi").json()["entreprise"] == "Plomberie Paul"
    assert connecter(client, ADRESSE, "MotDePasseDeLAttaquant1").status_code == 401


def test_l_adresse_de_l_admin_ne_suffit_pas(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "admin@dicto.fr")
    r = inscription(client, email="admin@dicto.fr")
    with TestSession() as db:  # l'imposteur a même une 2FA… mais pas la boîte e-mail
        u = db.scalar(select(Utilisateur).where(Utilisateur.email == "admin@dicto.fr"))
        from app import security
        assert not security.est_admin(u)
    ok = client.post("/auth/email/verifier", json={"token_temporaire": r["token_temporaire"], "code": dernier_code("admin@dicto.fr")})
    token = ok.json()["access_token"]
    assert client.get("/auth/moi", headers=auth(token)).json()["admin"]
    # Confirmé : formule la plus complète offerte tout de suite, sans attendre un redémarrage
    assert client.get("/auth/moi", headers=auth(token)).json()["formule_offerte"]
    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token))
    assert client.get("/admin/statistiques", headers=auth(token)).status_code == 200
