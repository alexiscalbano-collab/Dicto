import pyotp

MDP = "MotDePasseSolide2026"


def confirmer_en_base(email: str) -> None:
    """Raccourci des tests : l'adresse est prouvée (le parcours avec le code est dans test_verification_email.py)."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.models import Utilisateur
    from tests.conftest import TestSession

    with TestSession() as db:
        u = db.scalar(select(Utilisateur).where(Utilisateur.email == email.lower()))
        u.email_verifie_le = datetime.now(timezone.utc)
        db.commit()


def creer_compte(client, **donnees) -> str:
    """Inscription, adresse confirmée, connexion : renvoie le token de session."""
    corps = {"entreprise": "Plomberie Martin", "mot_de_passe": MDP, "accepte_conditions": True, **donnees}
    r = client.post("/auth/inscription", json=corps)
    assert r.status_code == 201 and r.json()["etape"] == "email", r.text
    confirmer_en_base(corps["email"])
    r = connecter(client, corps["email"], corps["mot_de_passe"])
    assert r.status_code == 200 and r.json()["etape"] == "complet", r.text
    return r.json()["access_token"]


def inscrire(client, email="patron@plomberie.fr"):
    return creer_compte(client, email=email)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def connecter(client, email="patron@plomberie.fr", mdp=MDP):
    return client.post("/auth/connexion", data={"username": email, "password": mdp})


def test_inscription_puis_moi(client):
    token = inscrire(client)
    r = client.get("/auth/moi", headers=auth(token))
    assert r.status_code == 200
    assert r.json()["role"] == "patron"
    assert r.json()["entreprise"] == "Plomberie Martin"


def test_mot_de_passe_trop_court_refuse(client):
    r = client.post("/auth/inscription", json={"entreprise": "X Co", "email": "a@b.fr", "mot_de_passe": "court", "accepte_conditions": True})
    assert r.status_code == 422


def test_email_deja_utilise_reponse_neutre(client):
    """Même réponse qu'une adresse libre : l'inscription ne révèle pas qui a un compte."""
    inscrire(client)
    libre = client.post("/auth/inscription", json={"entreprise": "Autre", "email": "libre@plomberie.fr", "mot_de_passe": MDP, "accepte_conditions": True})
    prise = client.post("/auth/inscription", json={"entreprise": "Autre", "email": "patron@plomberie.fr", "mot_de_passe": MDP, "accepte_conditions": True})
    assert libre.status_code == prise.status_code == 201
    assert libre.json().keys() == prise.json().keys() and prise.json()["etape"] == "email"
    assert connecter(client).json()["etape"] == "complet"  # le vrai compte n'a pas bougé


def test_connexion_mauvais_mdp_meme_message_que_compte_inconnu(client):
    inscrire(client)
    r1 = connecter(client, mdp="mauvais-mot-de-passe")
    r2 = connecter(client, email="inconnu@x.fr")
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def test_anti_brute_force(client):
    inscrire(client)
    for _ in range(5):
        assert connecter(client, mdp="faux-faux-faux").status_code == 401
    # même le bon mot de passe est bloqué pendant 15 min
    assert connecter(client).status_code == 429


def test_parcours_2fa_complet(client):
    token = inscrire(client)

    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    # mauvais code refusé
    assert client.post("/auth/2fa/confirmer", json={"code": "000000"}, headers=auth(token)).status_code == 400
    r = client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token))
    assert r.json()["totp_actif"] is True

    # la connexion demande maintenant le code
    r = connecter(client)
    assert r.json()["etape"] == "2fa"
    temp = r.json()["token_temporaire"]

    # le token temporaire ne donne accès à rien
    assert client.get("/auth/moi", headers=auth(temp)).status_code == 401

    # mauvais code
    assert client.post("/auth/verification", json={"token_temporaire": temp, "code": "123456"}).status_code == 401
    # bon code
    r = client.post("/auth/verification", json={"token_temporaire": temp, "code": pyotp.TOTP(secret).now()})
    assert r.json()["etape"] == "complet"
    assert client.get("/auth/moi", headers=auth(r.json()["access_token"])).json()["totp_actif"] is True


def test_desactiver_2fa_exige_mdp_et_code(client):
    token = inscrire(client)
    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token))

    code = pyotp.TOTP(secret).now()
    assert client.post("/auth/2fa/desactiver", json={"mot_de_passe": "faux", "code": code}, headers=auth(token)).status_code == 400
    r = client.post("/auth/2fa/desactiver", json={"mot_de_passe": MDP, "code": code}, headers=auth(token))
    assert r.json() == {"totp_actif": False}


def test_sessions_et_deconnexion(client):
    t1 = inscrire(client)
    t2 = connecter(client).json()["access_token"]

    sessions = client.get("/auth/sessions", headers=auth(t1)).json()
    assert len(sessions) == 2
    autre = next(s for s in sessions if not s["actuelle"])

    # déconnecter l'autre appareil
    assert client.post(f"/auth/sessions/{autre['id']}/revoquer", headers=auth(t1)).status_code == 200
    assert client.get("/auth/moi", headers=auth(t2)).status_code == 401
    assert client.get("/auth/moi", headers=auth(t1)).status_code == 200

    # tout déconnecter
    client.post("/auth/sessions/revoquer-tout", headers=auth(t1))
    assert client.get("/auth/moi", headers=auth(t1)).status_code == 401


def test_on_ne_peut_pas_revoquer_la_session_d_un_autre(client):
    t_a = inscrire(client, "a@a.fr")
    t_b = inscrire(client, "b@b.fr")
    sid_b = client.get("/auth/sessions", headers=auth(t_b)).json()[0]["id"]
    assert client.post(f"/auth/sessions/{sid_b}/revoquer", headers=auth(t_a)).status_code == 404


def test_routes_protegees_sans_token(client):
    assert client.get("/auth/moi").status_code == 401
    assert client.post("/assistant", json={"question": "test"}).status_code == 401


# ---------- Cookie de session (navigateur) ----------

def test_cookie_httponly_pose_a_la_connexion(client):
    inscrire(client)
    client.cookies.clear()
    r = connecter(client)
    cookie = r.headers["set-cookie"]
    assert "dicto_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie or "samesite=strict" in cookie.lower()


def test_cookie_seul_suffit_pour_etre_connecte(client):
    inscrire(client)
    # pas d'en-tête Authorization : uniquement le cookie gardé par le client
    assert client.get("/auth/moi").status_code == 200


def test_pas_de_cookie_tant_que_2fa_pas_validee(client):
    token = inscrire(client)
    secret = client.post("/auth/2fa/activer", headers=auth(token)).json()["secret"]
    client.post("/auth/2fa/confirmer", json={"code": pyotp.TOTP(secret).now()}, headers=auth(token))
    client.cookies.clear()
    r = connecter(client)
    assert r.json()["etape"] == "2fa"
    assert "dicto_session" not in r.headers.get("set-cookie", "")
    assert client.get("/auth/moi").status_code == 401


def test_deconnexion(client):
    inscrire(client)
    r = client.post("/auth/deconnexion")
    assert r.status_code == 200
    assert client.get("/auth/moi").status_code == 401


def test_limiteur_oublie_les_echecs_expires(monkeypatch):
    """Les IP et e-mails sans échec récent sont retirés : la mémoire ne grossit pas."""
    from app.security import LimiteurTentatives

    horloge = [1000.0]
    monkeypatch.setattr("app.security.time.monotonic", lambda: horloge[0])
    lim = LimiteurTentatives(max_echecs=2, fenetre=60)
    lim.verifier("ip-jamais-vue")
    assert lim._echecs == {}  # une simple vérification ne crée pas d'entrée
    lim.echec("a@x.fr", "1.2.3.4")
    horloge[0] += 61
    lim.verifier("a@x.fr")
    assert "a@x.fr" not in lim._echecs
    lim._purger()
    assert lim._echecs == {}


def test_inscription_exige_les_conditions(client):
    r = client.post("/auth/inscription", json={"entreprise": "Plomberie Martin", "email": "x@plomberie.fr", "mot_de_passe": MDP})
    assert r.status_code == 400 and "conditions générales" in r.json()["detail"]


def test_acceptation_des_conditions_enregistree(client):
    from sqlalchemy import select

    from app.config import settings
    from app.models import Utilisateur
    from tests.conftest import TestSession

    inscrire(client)
    with TestSession() as db:
        user = db.scalar(select(Utilisateur))
        assert user.conditions_version == settings.conditions_version and user.conditions_acceptees_le is not None
