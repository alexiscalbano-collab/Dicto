from sqlalchemy import func, select

from app.models import Morceau
from app.services import rag
from app.services.decoupage import TAILLE_MAX, decouper
from tests.conftest import TestSession
from tests.test_auth import auth, inscrire
from tests.test_documents import envoyer, pdf, xlsx

CATALOGUE = (
    "CATALOGUE SANITAIRE 2026",
    "REC-120 Receveur extra-plat 120x90 blanc 389,00 EUR HT",
    "REC-140 Receveur extra-plat 140x90 blanc 449,00 EUR HT",
    "SPEC-KIT6 Kit etancheite SPEC natte bandes angles 6 m2 145,00 EUR HT",
    "PAR-FIX90 Paroi vitree fixe 90 cm verre 8 mm 320,00 EUR HT",
    "CE-200 Chauffe-eau electrique 200 L vertical 549,00 EUR HT",
    "WC-SUSP Pack WC suspendu bati cuvette plaque 495,00 EUR HT",
)


def tarifs_txt() -> bytes:
    return (
        "Tarifs main d'oeuvre 2026\n"
        "Taux horaire plomberie : 52 euros HT de l'heure\n"
        "Pose faience murale : 55 euros HT le m2\n"
        "Depose baignoire et evacuation des gravats : 280 euros HT forfait\n"
    ).encode()


def chercher(client, token, q, k=5):
    r = client.get("/documents/recherche", params={"q": q, "k": k}, headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Découpage ----------

def test_decoupage_garde_page_et_repete_l_en_tete_des_tableaux():
    lignes = "\n".join(f"REF-{i} | Article numero {i} avec une description assez longue | {i},00" for i in range(60))
    texte = f"[Feuille : Catalogue]\nRéférence | Désignation | Prix HT\n{lignes}\n\n[Page 2]\nAcompte de 30 %."
    passages = decouper(texte, "tarifs.xlsx")
    tableau = [p for p in passages if p.contexte == "tarifs.xlsx · Feuille : Catalogue"]
    assert len(tableau) > 1
    assert all(p.contenu.startswith("Référence | Désignation | Prix HT\n") for p in tableau)
    assert all(len(p.contenu) <= TAILLE_MAX + 10 for p in passages)
    assert passages[-1].contexte == "tarifs.xlsx · Page 2" and "Acompte" in passages[-1].contenu
    # aucune ligne perdue
    assert sum(p.contenu.count("REF-") for p in tableau) == 60


def test_decoupage_d_un_long_paragraphe():
    texte = " ".join(["Les travaux sont garantis dix ans au titre de la garantie décennale."] * 40)
    passages = decouper(texte, "cgv.docx")
    assert len(passages) > 1 and all(len(p.contenu) <= TAILLE_MAX for p in passages)


def test_decoupage_texte_vide():
    assert decouper(None, "x.pdf") == [] and decouper("", "x.pdf") == []


# ---------- Indexation ----------

def test_envoi_indexe_le_document(client):
    token = inscrire(client)
    doc = envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE)).json()
    assert doc["nb_morceaux"] >= 1
    with TestSession() as db:
        assert db.scalar(select(func.count()).select_from(Morceau)) == doc["nb_morceaux"]


def test_document_sans_texte_non_indexe(client):
    from tests.test_documents import pdf_vide

    token = inscrire(client)
    assert envoyer(client, token, "scan.pdf", pdf_vide()).json()["nb_morceaux"] == 0


def test_echec_d_indexation_ne_bloque_pas_l_envoi_puis_reindexation(client, monkeypatch):
    token = inscrire(client)
    vrai_indexer = rag.indexer

    def plante(*_):
        raise OSError("modèle pas encore téléchargé")

    monkeypatch.setattr(rag, "indexer", plante)
    doc = envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE)).json()
    assert doc["statut"] == "pret" and doc["nb_morceaux"] == 0

    monkeypatch.setattr(rag, "indexer", vrai_indexer)
    bilan = client.post("/documents/reindexer", headers=auth(token)).json()
    assert bilan["documents"] == 1 and bilan["passages"] >= 1
    assert chercher(client, token, "receveur 120x90")
    # déjà indexé : rien à refaire, sauf si on demande tout
    assert client.post("/documents/reindexer", headers=auth(token)).json()["documents"] == 0
    assert client.post("/documents/reindexer?tout=true", headers=auth(token)).json()["documents"] == 1


# ---------- Recherche ----------

def test_recherche_retrouve_le_bon_prix(client):
    token = inscrire(client)
    envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE))
    envoyer(client, token, "tarifs.txt", tarifs_txt())
    envoyer(client, token, "prix.xlsx", xlsx())

    r = chercher(client, token, "receveur 120x90")
    assert "389" in r[0]["contenu"]  # présent dans le catalogue PDF et dans prix.xlsx
    assert {"catalogue.pdf", "prix.xlsx"} <= {x["nom"] for x in r[:2]}

    r = chercher(client, token, "SPEC-KIT6")
    assert "145" in r[0]["contenu"]

    r = chercher(client, token, "taux horaire plomberie")
    assert "52" in r[0]["contenu"] and r[0]["nom"] == "tarifs.txt"
    assert r[0]["score"] > 0


def test_recherche_ignore_majuscules_et_accents(client):
    token = inscrire(client)
    envoyer(client, token, "prix.xlsx", xlsx())  # contient « Faïence murale 30x60 »
    r = chercher(client, token, "FAIENCE 30x60")
    assert r and "Faïence" in r[0]["contenu"]


def test_recherche_isolee_par_entreprise(client):
    t_a = inscrire(client, "a@a.fr")
    t_b = inscrire(client, "b@b.fr")
    envoyer(client, t_a, "catalogue.pdf", pdf(CATALOGUE))
    assert chercher(client, t_b, "receveur 120x90") == []
    assert chercher(client, t_a, "receveur 120x90")


def test_suppression_retire_les_passages(client):
    token = inscrire(client)
    doc = envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE)).json()
    client.delete(f"/documents/{doc['id']}", headers=auth(token))
    assert chercher(client, token, "receveur 120x90") == []
    with TestSession() as db:
        assert db.scalar(select(func.count()).select_from(Morceau)) == 0


def test_recherche_validation_et_connexion(client):
    token = inscrire(client)
    assert client.get("/documents/recherche", params={"q": "a"}, headers=auth(token)).status_code == 422
    client.cookies.clear()
    assert client.get("/documents/recherche", params={"q": "receveur"}).status_code == 401
    token = inscrire(client, "autre@t.fr")
    assert chercher(client, token, "receveur") == []  # aucun document


def test_catalogue_decoupe_en_passages_courts():
    lignes = "\n".join(f"REF-{i} Article {i} {i},00 EUR HT" for i in range(30))
    passages = decouper(f"[Page 1]\nCATALOGUE 2026\n{lignes}", "catalogue.pdf")
    assert len(passages) >= 4
    assert all(len(p.contenu.splitlines()) <= 8 for p in passages)


def test_texte_suivi_garde_des_passages_longs():
    paragraphe = "Les travaux sont garantis dix ans au titre de la garantie décennale, sur présentation de la facture."
    passages = decouper("\n".join([paragraphe] * 5), "cgv.docx")
    assert len(passages) == 1  # lignes longues : pas de limite en lignes, seulement en caractères


def test_nouvelle_version_de_decoupage_repasse_a_preparer(client, monkeypatch):
    from app.services import decoupage

    token = inscrire(client)
    doc = envoyer(client, token, "catalogue.pdf", pdf(CATALOGUE)).json()
    assert doc["a_preparer"] is False

    monkeypatch.setattr(decoupage, "VERSION", decoupage.VERSION + 1)
    liste = client.get("/documents", headers=auth(token)).json()
    assert liste[0]["a_preparer"] is True
    assert client.post("/documents/reindexer", headers=auth(token)).json()["documents"] == 1
    assert client.get("/documents", headers=auth(token)).json()[0]["a_preparer"] is False


def test_analyse_des_mots():
    from app.services.embeddings import mots

    assert mots("receveur 120 par 90") == ["receveur", "120", "90"]  # « par » est un mot vide
    assert "90" not in mots("PAR-FIX90") and "par" not in mots("PAR-FIX90")
    assert {"rec-120", "rec", "120", "120x90", "90"} <= set(mots("REC-120 120x90"))
    assert "faience" in mots("Faïence")
    assert {"120x90", "120", "90"} <= set(mots("Receveur 120×90"))  # signe × des PDF


def test_dimension_ne_confond_pas_paroi_et_receveur(client):
    token = inscrire(client)
    lignes = [
        "REC-090 Receveur extra-plat 90x90 blanc 249,00 EUR",
        "REC-120 Receveur extra-plat 120x90 blanc 389,00 EUR",
        "REC-140 Receveur extra-plat 140x90 blanc 449,00 EUR",
    ] + [f"ART-{i} Article divers numero {i} 10,00 EUR" for i in range(6)] + [
        "PAR-FIX90 Paroi vitree fixe 90 cm 320,00 EUR",
        "PAR-FIX120 Paroi vitree fixe 120 cm 410,00 EUR",
    ]
    envoyer(client, token, "catalogue.pdf", pdf(tuple(lignes)))
    r = chercher(client, token, "receveur 120 par 90")
    assert "REC-120" in r[0]["contenu"]
