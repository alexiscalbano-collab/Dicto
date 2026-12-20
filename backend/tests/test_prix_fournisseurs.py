"""Prix fournisseurs : tarifs importés (promos), recherche internet (fausse API Mistral), quota, cache, reprise d'un prix."""
import json
from datetime import date

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Entreprise
from app.services import llm
from app.services import prix_fournisseurs as pf
from tests.conftest import TestSession
from tests.test_auth import auth, inscrire
from tests.test_documents import envoyer
from tests.test_tva import L, devis

TARIF = (
    "Désignation;Réf.;Prix HT (€);Prix promo HT (€);Fin promo\n"
    "Receveur de douche extra-plat 120×90;REC-120;265,00;229,00;31/01/2099\n"
    "Mitigeur thermostatique de douche;MIT-TH;142,00\n"
    "Paroi vitrée 120 cm;PAR-120;298,00;250,00;01/01/2020\n"
).encode()


def preparer(client, formule="pro"):
    token = inscrire(client)
    envoyer(client, token, "Tarif Cedeo décembre.csv", TARIF, categorie="fournisseur")
    d = devis(client, token, [L("Receveur extra-plat 120x90", 389), L("Mitigeur thermostatique", 185),
                              L("Paroi vitrée 120 cm", 420), L("Pose receveur", 150)])
    with TestSession() as db:
        e = db.scalar(select(Entreprise))
        e.formule = formule
        db.commit()
    return token, d


def offres_par_libelle(r):
    return {l["libelle"]: l["offres"] for l in r["lignes"]}


def test_tarifs_importes_promos_et_main_d_oeuvre(client):
    token, d = preparer(client)
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={}, headers=auth(token)).json()
    offres = offres_par_libelle(r)
    assert "Pose receveur" not in offres  # main-d'œuvre : rien à acheter
    rec = offres["Receveur extra-plat 120x90"][0]
    assert rec["fournisseur"] == "Cedeo" and rec["origine"] == "document"
    assert rec["promo"] and rec["prix_ht"] == 229.0 and rec["prix_avant_promo"] == 265.0
    assert rec["fin_promo"] == "2099-01-31"
    assert offres["Mitigeur thermostatique"][0]["prix_ht"] == 142.0 and not offres["Mitigeur thermostatique"][0]["promo"]
    paroi = offres["Paroi vitrée 120 cm"][0]
    assert not paroi["promo"] and paroi["prix_ht"] == 298.0  # promotion terminée : prix normal
    assert not r["internet"]["demande"]


def test_tarif_fournisseur_jamais_recopie_dans_un_devis_dicte(client):
    from app.services import devis as service
    token = inscrire(client)
    envoyer(client, token, "Tarif Cedeo.csv", TARIF, categorie="fournisseur")
    with TestSession() as db:
        e = db.scalar(select(Entreprise))
        assert service.extraits_utiles(db, e.id, "receveur extra-plat") == []


def test_reglages_et_fournisseurs_detectes(client):
    token, _ = preparer(client)
    r = client.get("/prix-fournisseurs", headers=auth(token)).json()
    assert r["fournisseurs_detectes"] == ["Cedeo"] and r["coef_marge"] == 1.0
    assert r["quota_mensuel"] == 150
    r = client.put("/prix-fournisseurs", json={"fournisseurs": ["Cedeo", " cedeo ", "Point P"], "coef_marge": 1.3},
                   headers=auth(token)).json()
    assert r["fournisseurs"] == ["Cedeo", "Point P"] and r["fournisseurs_detectes"] == [] and r["coef_marge"] == 1.3
    assert client.put("/prix-fournisseurs", json={"coef_marge": 0.5}, headers=auth(token)).status_code == 422


def test_reprendre_un_prix_avec_le_coefficient(client):
    token, d = preparer(client)
    client.put("/prix-fournisseurs", json={"coef_marge": 1.3}, headers=auth(token))
    ligne = d["lignes"][0]
    r = client.post(f"/devis/{d['id']}/lignes/{ligne['id']}/prix-fournisseur",
                    json={"prix_achat_ht": 229, "fournisseur": "Cedeo", "fin_promo": "2099-01-31"}, headers=auth(token))
    assert r.status_code == 200, r.text
    l = r.json()["lignes"][0]
    assert l["prix_unitaire"] == 297.7 and l["statut"] == "valide"
    assert l["remarque"] == "Achat 229,00 € HT chez Cedeo, promo jusqu'au 31/01/2099 × 1,3"
    autre = inscrire(client, "autre@exemple.fr")
    assert client.post(f"/devis/{d['id']}/lignes/{ligne['id']}/prix-fournisseur",
                       json={"prix_achat_ht": 1, "fournisseur": "X"}, headers=auth(autre)).status_code == 404


# ---------- Internet ----------

def reponse_mistral(offres: list[dict], urls: list[str], recherches=2) -> dict:
    return {
        "outputs": [
            {"type": "tool.execution", "name": "web_search"},
            {"type": "message.output", "content": [
                {"type": "text", "text": "```json\n" + json.dumps({"offres": offres}) + "\n```"},
                *({"type": "tool_reference", "tool": "web_search", "title": "page", "url": u} for u in urls),
            ]},
        ],
        "usage": {"connectors": {"web_search": recherches}},
    }


@pytest.fixture
def faux_mistral(monkeypatch):
    monkeypatch.setattr(settings, "mistral_api_key", "cle-de-test")
    appels = []

    def gerer(requete: httpx.Request) -> httpx.Response:
        corps = json.loads(requete.content)
        appels.append(corps)
        assert requete.url.path == "/v1/conversations"
        assert corps["store"] is False and corps["tools"] == [{"type": "web_search"}]
        return httpx.Response(200, json=reponse_mistral([
            {"article": 1, "fournisseur": "Leroy Merlin", "designation": "Receveur 120x90", "prix_ttc": 299.9,
             "promo": True, "prix_avant_promo": 349.9, "fin_promo": "2099-01-15",
             "url": "https://www.leroymerlin.fr/produits/receveur-120.html"},
            {"article": 1, "fournisseur": "Inventé", "prix_ttc": 10, "url": "https://site-jamais-lu.fr/x"},
            {"article": 2, "fournisseur": "ManoMano", "prix_ttc": "164,90 €", "url": "https://www.manomano.fr/m"},
        ], ["https://www.leroymerlin.fr/produits/receveur-120.html", "https://www.manomano.fr/m"]))

    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    return appels


def test_recherche_internet_verifiee_cache_et_quota(client, faux_mistral):
    token, d = preparer(client)
    client.put("/prix-fournisseurs", json={"fournisseurs": ["Leroy Merlin"]}, headers=auth(token))
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert r["internet"]["fait"] and r["internet"]["restantes"] == 148
    assert len(faux_mistral) == 1  # un seul appel pour tout le devis
    envoye = faux_mistral[0]["inputs"][0]["content"]
    assert "Leroy Merlin" in envoye and "M. Martin" not in envoye  # jamais le client
    rec = offres_par_libelle(r)["Receveur extra-plat 120x90"]
    internet = [o for o in rec if o["origine"] == "internet"]
    assert len(internet) == 1  # l'offre d'une page jamais consultée est écartée
    assert internet[0]["promo"] and internet[0]["prix_ttc"] == 299.9 and internet[0]["prix_reference_ht"] == 249.92
    assert [o["origine"] for o in rec] == ["document", "internet"]  # du moins cher au plus cher
    mit = offres_par_libelle(r)["Mitigeur thermostatique"]
    assert [o["prix_reference_ht"] for o in mit] == [137.42, 142.0]  # 164,90 € TTC moins cher que 142 € HT

    # 2e fois : tout vient du cache, rien n'est décompté
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert len(faux_mistral) == 1 and r["internet"]["fait"] and r["internet"]["restantes"] == 148


def test_quota_et_formule_decouverte(client, faux_mistral):
    token, d = preparer(client, formule="decouverte")
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert not r["internet"]["fait"] and "Découverte" in r["internet"]["message"] and faux_mistral == []

    with TestSession() as db:
        e = db.scalar(select(Entreprise))
        e.formule = "solo"
        db.add(pf.RecherchePrix(entreprise_id=e.id, nb_articles=8, nb_recherches=50))
        db.commit()
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert "Quota" in r["internet"]["message"] and faux_mistral == []
    assert offres_par_libelle(r)["Receveur extra-plat 120x90"]  # les tarifs importés restent comparés


def test_internet_indisponible_sans_cle(client, monkeypatch):
    monkeypatch.setattr(settings, "mistral_api_key", "")
    token, d = preparer(client)
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert not r["internet"]["fait"] and "pas activée" in r["internet"]["message"]
    assert client.get("/prix-fournisseurs", headers=auth(token)).json()["internet_disponible"] is False


def test_erreur_de_l_api_n_est_pas_decomptee(client, monkeypatch):
    monkeypatch.setattr(settings, "mistral_api_key", "cle")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(lambda r: httpx.Response(429)))
    token, d = preparer(client)
    r = client.post(f"/devis/{d['id']}/prix-fournisseurs", json={"internet": True}, headers=auth(token)).json()
    assert "Trop de recherches" in r["internet"]["message"] and r["internet"]["restantes"] == 150


def test_lecture_des_tarifs_sans_tableau():
    aujourd_hui = date(2026, 12, 20)
    o = pf._offre_ligne("Mitigeur Grohe — promo 119,00 € au lieu de 142,00 € jusqu'au 15/01", None, "Doc", aujourd_hui)
    assert o["promo"] and o["prix_ht"] == 119.0 and o["prix_avant_promo"] == 142.0 and o["fin_promo"] == "2027-01-15"
    assert pf.est_fourniture("Chauffe-eau 200 L") and not pf.est_fourniture("Déplacement")
    assert pf.nom_document("Exemple – Tarif fournisseur Sanitaire Sud décembre 2026.csv") == "Sanitaire Sud"
    assert pf.nom_document("Tarifs.pdf") == "Tarifs"
    assert not pf.est_fourniture("Mise en place", "h") and not pf.est_fourniture("Tenue comptable mensuelle")
