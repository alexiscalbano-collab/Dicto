"""Acceptation du devis en ligne par le client, avec un lien secret."""
from datetime import datetime, timedelta, timezone

from app import security
from app.models import Devis
from tests.test_auth import auth, inscrire
from tests.test_pdf_envoi import boite, texte_pdf  # noqa: F401  (fixture)
from tests.test_tva import L, devis


def lien(client, token, devis_id) -> str:
    r = client.post(f"/devis/{devis_id}/lien", headers=auth(token))
    assert r.status_code == 200, r.text
    assert "/accepter#jeton=" in r.json()["url"]
    return r.json()["url"].split("#jeton=", 1)[1]


def setup_function():
    security.limiteur._echecs.clear()


def test_le_client_lit_et_accepte(client, boite):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000), L("Chaudière", 2000, 5.5)])
    jeton = lien(client, token, d["id"])
    assert client.get(f"/devis/{d['id']}", headers=auth(token)).json()["lien_actif"] is True

    vu = client.post("/public/devis", json={"jeton": jeton})
    assert vu.status_code == 200, vu.text
    vu = vu.json()
    assert vu["numero"] == d["numero"] and vu["total_ttc"] == 3210.0 and vu["statut"] == "en_attente"
    assert [l["taux_tva"] for l in vu["lignes"]] == [10.0, 5.5]
    assert client.post("/public/devis/pdf", json={"jeton": jeton}).headers["content-type"] == "application/pdf"

    assert client.post("/public/devis/accepter", json={"jeton": jeton, "nom": "Jean Martin"}).status_code == 400
    r = client.post("/public/devis/accepter", json={"jeton": jeton, "nom": "  Jean   Martin ", "accepte": True},
                    headers={"user-agent": "Navigateur test"})
    assert r.status_code == 200 and r.json()["statut"] == "accepte" and r.json()["signe_par"] == "Jean Martin"
    assert len(boite) == 1 and "accepté" in boite[0][0][1]

    d2 = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    assert d2["statut"] == "accepte" and d2["signe_par"] == "Jean Martin" and d2["lien_actif"] is False
    t = " ".join(texte_pdf(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content).split())
    assert "Accepté en ligne le" in t and "Jean Martin" in t

    # Deuxième clic : rien ne change ; plus de modification ni de refus possible
    assert client.post("/public/devis/accepter", json={"jeton": jeton, "nom": "Autre", "accepte": True}).json()["signe_par"] == "Jean Martin"
    assert client.post("/public/devis/refuser", json={"jeton": jeton}).status_code == 409
    corps = {"titre": "Autre", "client": "M. Martin", "taux_tva": 10, "lignes": [L("Pose", 1)], "statut": "accepte"}
    assert client.put(f"/devis/{d['id']}", json=corps, headers=auth(token)).status_code == 409
    assert client.post(f"/devis/{d['id']}/lien", headers=auth(token)).status_code == 409


def test_refus_avec_motif(client, boite):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    jeton = lien(client, token, d["id"])
    r = client.post("/public/devis/refuser", json={"jeton": jeton, "motif": "Trop cher"})
    assert r.status_code == 200 and r.json()["statut"] == "refuse"
    d2 = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    assert d2["statut"] == "refuse" and d2["refus_motif"] == "Trop cher"
    assert "Trop cher" in boite[0][0][2]
    # Cliquer « refuser » en boucle n'envoie pas un e-mail par clic
    for _ in range(5):
        assert client.post("/public/devis/refuser", json={"jeton": jeton, "motif": "Spam"}).status_code == 200
    assert len(boite) == 1 and client.get(f"/devis/{d['id']}", headers=auth(token)).json()["refus_motif"] == "Trop cher"
    # Il peut encore changer d'avis tant que le lien est valable
    assert client.post("/public/devis/accepter", json={"jeton": jeton, "nom": "Jean", "accepte": True}).json()["statut"] == "accepte"


def test_lien_faux_perime_ou_remplace(client, boite):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    ancien = lien(client, token, d["id"])
    nouveau = lien(client, token, d["id"])
    assert client.post("/public/devis", json={"jeton": ancien}).status_code == 404
    assert client.post("/public/devis", json={"jeton": nouveau}).status_code == 200
    assert client.post("/public/devis", json={"jeton": "n'importe quoi"}).status_code == 404
    assert client.post("/public/devis", json={"jeton": d["id"] + ".faux"}).status_code == 404

    # Périmé
    from tests.conftest import _get_db_test
    db = next(_get_db_test())
    objet = db.get(Devis, __import__("uuid").UUID(d["id"]))
    objet.lien_expire_le = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    assert client.post("/public/devis", json={"jeton": nouveau}).status_code == 410


def test_modifier_le_devis_coupe_le_lien(client, boite):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    jeton = lien(client, token, d["id"])
    d = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    corps = {"titre": d["titre"], "client": d["client"], "adresse": d["adresse"], "delai": d["delai"],
             "taux_tva": d["taux_tva"], "statut": d["statut"],
             "lignes": [{k: l[k] for k in ("id", "libelle", "quantite", "unite", "prix_unitaire", "statut", "taux_tva")}
                        for l in d["lignes"]]}
    # Simple changement de statut : le lien reste
    assert client.put(f"/devis/{d['id']}", json=corps, headers=auth(token)).status_code == 200
    assert client.post("/public/devis", json={"jeton": jeton}).status_code == 200
    corps["lignes"][0]["prix_unitaire"] = 1200
    assert client.put(f"/devis/{d['id']}", json=corps, headers=auth(token)).status_code == 200
    assert client.post("/public/devis", json={"jeton": jeton}).status_code == 404


def test_lien_dans_l_email_et_essais_limites(client, boite):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "c@exemple.fr", "copie": False}, headers=auth(token)).status_code == 200
    texte = boite[0][0][2]
    assert "/accepter#jeton=" in texte
    jeton = texte.split("#jeton=", 1)[1].split()[0]
    assert client.post("/public/devis", json={"jeton": jeton}).status_code == 200
    for _ in range(5):
        client.post("/public/devis", json={"jeton": "x.y"})
    assert client.post("/public/devis", json={"jeton": jeton}).status_code == 429
    # Autre entreprise : pas accès à la route de lien
    autre = inscrire(client, email="autre@exemple.fr")
    assert client.post(f"/devis/{d['id']}/lien", headers=auth(autre)).status_code == 404
