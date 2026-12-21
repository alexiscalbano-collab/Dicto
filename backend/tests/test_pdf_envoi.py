"""Profil de l'entreprise, PDF du devis (mentions obligatoires) et envoi par e-mail."""
import io

import pytest
from PIL import Image
from pypdf import PdfReader

from app.services import entreprise as routes_entreprise
from app.services import devis_enregistres as mes_devis
from app.services import email
from tests.test_auth import auth, inscrire
from tests.test_mes_devis import brouillon, creer

SIRET = "73282932000074"  # SIRET valide (clé de Luhn)
PROFIL = {
    "nom": "Plomberie Martin",
    "forme_juridique": "EI",
    "adresse": "12 rue des Artisans",
    "code_postal": "31140",
    "ville": "Montberon",
    "telephone": "06 12 34 56 78",
    "email_contact": "contact@plomberie-martin.fr",
    "siret": "732 829 320 00074",
    "tva_intracom": "FR44732829320",
    "immatriculation": "RM 732 829 320 Toulouse",
    "assurance_nom": "MAAF Pro",
    "assurance_coordonnees": "Chaban, 79180 Chauray",
    "assurance_contrat": "DEC-123456",
    "assurance_zone": "France métropolitaine",
    "mediateur_nom": "CM2C",
    "mediateur_site": "www.cm2c.net",
}


def texte_pdf(contenu: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(contenu)).pages)


def png(largeur=300, hauteur=120) -> bytes:
    sortie = io.BytesIO()
    Image.new("RGB", (largeur, hauteur), (29, 78, 216)).save(sortie, format="PNG")
    return sortie.getvalue()


def pret(client, token, **surcharges) -> dict:
    """Profil complet + devis sans ligne à revoir."""
    assert client.put("/entreprise", json=PROFIL, headers=auth(token)).status_code == 200
    donnees = {
        "lignes": [l for l in brouillon()["lignes"] if l["statut"] in ("ok", "valide")],
        "client_email": "client@exemple.fr",
        "delai": "Début en mars, 3 jours",
    }
    return creer(client, token, **{**donnees, **surcharges})


@pytest.fixture
def boite(monkeypatch):
    """Capture les e-mails au lieu de les envoyer."""
    recus = []
    monkeypatch.setattr(email, "envoyer", lambda *a, **k: recus.append((a, k)))
    mes_devis.envois._echecs.clear()
    return recus


# ---------- Profil ----------

def test_profil_par_defaut_et_manquants(client):
    token = inscrire(client)
    p = client.get("/entreprise", headers=auth(token)).json()
    assert p["nom"] == "Plomberie Martin" and p["validite_jours"] == 30 and p["devis_gratuit"] is True
    assert "SIRET" in p["manquants"] and "médiateur de la consommation" in p["manquants"]
    assert p["modifiable"] is True and p["a_un_logo"] is False

    p = client.put("/entreprise", json=PROFIL, headers=auth(token)).json()
    assert p["manquants"] == [] and p["siret"] == SIRET


@pytest.mark.parametrize("champ, valeur", [
    ("siret", "73282932000075"), ("siret", "1234"), ("code_postal", "3114"), ("tva_intracom", "BE123"),
    ("email_contact", "pas-un-email"), ("validite_jours", 0),
])
def test_profil_valeurs_refusees(client, champ, valeur):
    token = inscrire(client)
    assert client.put("/entreprise", json={**PROFIL, champ: valeur}, headers=auth(token)).status_code == 422


def test_siret_la_poste():
    assert routes_entreprise.siret_valide("35600000049837")  # somme des chiffres multiple de 5
    assert not routes_entreprise.siret_valide("35600000049838")


def test_logo(client):
    token = inscrire(client)
    assert client.post("/entreprise/logo", files={"fichier": ("logo.gif", b"GIF89a....", "image/gif")}, headers=auth(token)).status_code == 415
    assert client.post("/entreprise/logo", files={"fichier": ("logo.png", b"\x89PNG\r\n\x1a\ncasse", "image/png")}, headers=auth(token)).status_code == 415
    r = client.post("/entreprise/logo", files={"fichier": ("logo.png", png(2000, 800), "image/png")}, headers=auth(token))
    assert r.status_code == 200 and r.json()["a_un_logo"] is True
    logo = client.get("/entreprise/logo", headers=auth(token))
    assert logo.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(logo.content)).size == (800, 320)  # réduit à 800 px
    assert client.delete("/entreprise/logo", headers=auth(token)).json()["a_un_logo"] is False
    assert client.get("/entreprise/logo", headers=auth(token)).status_code == 404


# ---------- PDF ----------

def test_pdf_refuse_si_incomplet_mais_apercu_possible(client):
    token = inscrire(client)
    d = creer(client, token)  # profil vide, 2 lignes à revoir
    assert len(d["a_completer_avant_envoi"]) == 2
    r = client.get(f"/devis/{d['id']}/pdf", headers=auth(token))
    assert r.status_code == 409 and "à revoir" in r.json()["detail"] and "SIRET" in r.json()["detail"]
    apercu = client.get(f"/devis/{d['id']}/pdf?apercu=true", headers=auth(token))
    assert apercu.status_code == 200 and apercu.content.startswith(b"%PDF")
    contenu = texte_pdf(apercu.content)
    assert "APERÇU" in contenu and "compléter avant envoi" in contenu


def test_pdf_complet_et_mentions_obligatoires(client):
    token = inscrire(client)
    client.post("/entreprise/logo", files={"fichier": ("logo.png", png(), "image/png")}, headers=auth(token))
    d = pret(client, token)
    assert d["a_completer_avant_envoi"] == []
    r = client.get(f"/devis/{d['id']}/pdf", headers=auth(token))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert f'filename="Devis-{d["numero"]}.pdf"' in r.headers["content-disposition"]
    t = texte_pdf(r.content)
    attendus = [
        "DEVIS", d["numero"], "Valable jusqu'au", "Devis gratuit",  # devis, date, validité, gratuité
        "Plomberie Martin", "12 rue des Artisans", "31140 Montberon", f"SIRET {SIRET}", "RM 732 829 320", "EI",
        "M. Martin", "Balma", "client@exemple.fr",  # client et chantier
        "Receveur extra-plat", "389,00", "150,00",  # détail HT
        "Total HT", "539,00", "TVA 10 %", "53,90", "Total TTC", "592,90",
        "Début en mars, 3 jours",  # délai
        "Acompte de 30 %", "Gestion des déchets",
        "décennale", "MAAF Pro", "DEC-123456", "France métropolitaine",  # assurance
        "médiateur de la consommation", "CM2C", "rétractation",
        "Devis reçu avant l'exécution des travaux", "Bon pour accord",
    ]
    manquants = [a for a in attendus if a not in t]
    assert manquants == [], manquants
    assert "APERÇU" not in t


def test_pdf_franchise_tva(client):
    token = inscrire(client)
    d = pret(client, token)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    fiche = client.get(f"/devis/{d['id']}", headers=auth(token)).json()
    assert fiche["franchise_tva"] is True and fiche["total_tva"] == 0 and fiche["total_ttc"] == 539.0
    t = texte_pdf(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content)
    assert "TVA non applicable, art. 293 B du CGI" in t and "TVA 10 %" not in t


def test_pdf_long_et_texte_piege(client):
    token = inscrire(client)
    lignes = [{"libelle": f"Ligne {i} <b>gras</b> & « guillemets » 120×90 m²", "quantite": 1.5, "unite": "m²",
               "prix_unitaire": 10, "statut": "valide"} for i in range(70)]
    d = pret(client, token, lignes=lignes, titre="Titre <script>alert(1)</script>")
    contenu = client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content
    lecteur = PdfReader(io.BytesIO(contenu))
    assert len(lecteur.pages) >= 2
    t = texte_pdf(contenu)
    assert "<b>gras</b> &" in t and "<script>" in t  # affiché tel quel, pas interprété
    assert "Désignation" in lecteur.pages[1].extract_text()  # en-tête du tableau répété
    assert "1 050,00" in t  # 70 × 1,5 × 10


# ---------- Envoi ----------

def test_envoi_par_email(client, boite):
    token = inscrire(client)
    d = pret(client, token)
    r = client.post(f"/devis/{d['id']}/envoyer", json={"email": "m.martin@exemple.fr"}, headers=auth(token))
    assert r.status_code == 200, r.text
    fiche = r.json()
    assert fiche["statut"] == "envoye" and fiche["envoye_a"] == "m.martin@exemple.fr" and fiche["envoye_le"]
    assert fiche["client_email"] == "m.martin@exemple.fr"

    (args, options), (args_copie, _) = boite
    destinataire, sujet, corps = args
    assert destinataire == "m.martin@exemple.fr" and sujet == f"Devis {d['numero']} – Plomberie Martin"
    assert "592,90 € TTC" in corps and "Devis reçu avant l'exécution des travaux" in corps
    nom, contenu, type_mime = options["pieces_jointes"][0]
    assert nom == f"Devis-{d['numero']}.pdf" and contenu.startswith(b"%PDF") and type_mime == "application/pdf"
    assert options["repondre_a"] == "contact@plomberie-martin.fr"  # le client répond à l'artisan
    assert args_copie[0] == "patron@plomberie.fr" and args_copie[1].startswith("[Copie]")


def test_envoi_message_perso_sans_copie_et_statut_conserve(client, boite):
    token = inscrire(client)
    d = pret(client, token)
    client.put(f"/devis/{d['id']}", json={**d, "statut": "accepte"}, headers=auth(token))
    r = client.post(f"/devis/{d['id']}/envoyer", json={"email": "m.martin@exemple.fr", "message": "Bonjour Paul, voici le devis.", "copie": False}, headers=auth(token))
    assert r.json()["statut"] == "accepte"  # on ne repasse pas un devis accepté en « envoyé »
    assert len(boite) == 1 and boite[0][0][2] == "Bonjour Paul, voici le devis."


def test_envoi_refuse(client, boite):
    token = inscrire(client)
    d = creer(client, token)
    r = client.post(f"/devis/{d['id']}/envoyer", json={"email": "m.martin@exemple.fr"}, headers=auth(token))
    assert r.status_code == 409 and boite == []
    assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "pas-un-email"}, headers=auth(token)).status_code == 422
    client.cookies.clear()
    autre = inscrire(client, email="autre@exemple.fr")
    assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "x@exemple.fr"}, headers=auth(autre)).status_code == 404
    assert client.get(f"/devis/{d['id']}/pdf?apercu=true", headers=auth(autre)).status_code == 404


def test_limite_d_envois(client, boite, monkeypatch):
    token = inscrire(client)
    d = pret(client, token)
    monkeypatch.setattr(mes_devis.envois, "max_echecs", 2)
    for _ in range(2):
        assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "a@exemple.fr", "copie": False}, headers=auth(token)).status_code == 200
    assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "a@exemple.fr", "copie": False}, headers=auth(token)).status_code == 429


def test_serveur_mail_en_panne(client, monkeypatch):
    import smtplib

    from app.config import settings

    class SmtpRefuse:
        def __init__(self, *a, **k):
            raise smtplib.SMTPAuthenticationError(535, b"refus")

    monkeypatch.setattr(settings, "smtp_host", "smtp.exemple.fr")
    monkeypatch.setattr(email.smtplib, "SMTP", SmtpRefuse)
    mes_devis.envois._echecs.clear()
    token = inscrire(client)
    d = pret(client, token)
    r = client.post(f"/devis/{d['id']}/envoyer", json={"email": "m.martin@exemple.fr"}, headers=auth(token))
    assert r.status_code == 502 and "identifiants" in r.json()["detail"]
    assert client.get(f"/devis/{d['id']}", headers=auth(token)).json()["statut"] == "brouillon"  # pas marqué envoyé


def test_vrai_smtp_appele_avec_piece_jointe(client, monkeypatch):
    from app.config import settings

    envoyes = []

    class FauxSmtp:
        def __init__(self, hote, port, timeout):
            assert (hote, port) == ("smtp-relay.brevo.com", 587)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self):
            envoyes.append("tls")
        def login(self, u, m):
            envoyes.append(("login", u))
        def send_message(self, msg):
            envoyes.append(msg)

    for cle, valeur in {"smtp_host": "smtp-relay.brevo.com", "smtp_port": 587, "smtp_utilisateur": "moi@smtp-brevo.com",
                        "smtp_mot_de_passe": "cle", "smtp_expediteur": "SCILAXS <a@exemple.fr>"}.items():
        monkeypatch.setattr(settings, cle, valeur)
    monkeypatch.setattr(email.smtplib, "SMTP", FauxSmtp)
    mes_devis.envois._echecs.clear()
    token = inscrire(client)
    d = pret(client, token)
    assert client.post(f"/devis/{d['id']}/envoyer", json={"email": "m.martin@exemple.fr", "copie": False}, headers=auth(token)).status_code == 200
    assert envoyes[0] == "tls" and envoyes[1] == ("login", "moi@smtp-brevo.com")  # chiffrement avant le mot de passe
    msg = envoyes[2]
    assert msg["To"] == "m.martin@exemple.fr" and msg["Reply-To"] == "contact@plomberie-martin.fr"
    pieces = [p for p in msg.iter_attachments()]
    assert pieces[0].get_filename() == f"Devis-{d['numero']}.pdf" and pieces[0].get_content().startswith(b"%PDF")
