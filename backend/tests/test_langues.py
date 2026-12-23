"""Devis et factures bilingues : le français (obligatoire, loi Toubon) et la langue du client en dessous."""
import io
import json
import os

import httpx
import pytest
from pypdf import PdfReader

from app.config import settings
from app.services import langues, llm
from tests.test_auth import auth, inscrire
from tests.test_factures import emettre
from tests.test_pdf_envoi import boite, pret, texte_pdf  # noqa: F401 (fixture)


@pytest.fixture
def traducteur(monkeypatch):
    """Faux modèle de langage : « EN: » devant chaque texte. Garde les textes demandés."""
    demandes = []

    def gerer(requete):
        corps = json.loads(requete.content)
        textes = json.loads(corps["messages"][1]["content"])["textes"]
        demandes.append(textes)
        contenu = json.dumps({"traductions": [f"EN: {t}" for t in textes]})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": contenu}})

    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    return demandes


def plat(contenu: bytes) -> str:
    return " ".join(texte_pdf(contenu).split())


def test_devis_bilingue(client, traducteur):
    token = inscrire(client)
    d = pret(client, token, langue="en")
    assert d["langue"] == "en" and d["traduction_complete"] is True
    assert any(d["titre"] in demande for demande in traducteur)
    texte = plat(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content)
    # le français reste, la traduction s'ajoute
    for francais, anglais in (("DEVIS", "QUOTE"), ("Total HT", "Total excl. VAT"), ("Désignation", "Description"),
                              ("Date et signature", "Date and signature")):
        assert francais in texte and anglais in texte
    assert f"EN: {d['lignes'][0]['libelle']}" in texte
    assert "Le français fait foi" in texte and "French is the reference language" in texte
    # enregistrer sans rien changer ne redemande pas de traduction
    avant = len(traducteur)
    client.put(f"/devis/{d['id']}", json={**d, "client": d["client"], "statut": "brouillon"}, headers=auth(token))
    assert len(traducteur) == avant


def test_en_francais_aucun_appel_et_pdf_inchange(client, traducteur):
    token = inscrire(client)
    d = pret(client, token)
    assert d["langue"] == "fr" and d["traduction_complete"] is True and traducteur == []
    texte = plat(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content)
    assert "QUOTE" not in texte and "fait foi" not in texte


def test_modele_indisponible_puis_retraduction(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_fournisseur", "ollama")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("non"))))
    token = inscrire(client)
    d = pret(client, token, langue="de")
    assert d["traduction_complete"] is False
    texte = plat(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content)
    assert "ANGEBOT" in texte and "Gesamt netto" in texte  # les intitulés fixes sont traduits quand même

    def gerer(requete):
        textes = json.loads(json.loads(requete.content)["messages"][1]["content"])["textes"]
        contenu = json.dumps({"traductions": [f"DE: {t}" for t in textes]})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": contenu}})

    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    d = client.post(f"/devis/{d['id']}/traduire", headers=auth(token)).json()
    assert d["traduction_complete"] is True


def test_langue_inconnue_refusee(client):
    token = inscrire(client)
    d = pret(client, token)
    r = client.put(f"/devis/{d['id']}", json={**d, "langue": "xx", "statut": "brouillon"}, headers=auth(token))
    assert r.status_code == 422


def test_factures_bilingues_et_figees(client, traducteur):
    from tests.test_facturx import xml_du_pdf
    token = inscrire(client)
    d = pret(client, token, langue="es")
    a = client.post(f"/factures/acompte/{d['id']}", json={"pourcentage": 30}, headers=auth(token)).json()
    f = emettre(client, token, d["id"]).json()
    assert f["langue"] == "es" and f["electronique"] is True
    texte = plat(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content)
    assert "FACTURE" in texte and "FACTURA" in texte and f"EN: {d['lignes'][0]['libelle']}" in texte
    assert "Fecha de vencimiento" in texte
    acompte = plat(client.get(f"/factures/{a['id']}/pdf", headers=auth(token)).content)
    assert "Anticipo del 30 % sobre el presupuesto" in acompte
    xml_du_pdf(client, token, f["id"])  # Factur-X toujours valide (XSD et Schematron), en français
    pdf = client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content
    if os.environ.get("FACTURES_PDF"):  # la CI passe aussi la facture bilingue (police italique) à veraPDF
        os.makedirs(os.environ["FACTURES_PDF"], exist_ok=True)
        open(os.path.join(os.environ["FACTURES_PDF"], "bilingue.pdf"), "wb").write(pdf)
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for police in page["/Resources"]["/Font"].values():
            p = police.get_object()
            desc = p.get("/FontDescriptor") or p["/DescendantFonts"][0].get_object()["/FontDescriptor"]
            assert "/FontFile2" in desc.get_object(), f"police non embarquée : {p.get('/BaseFont')}"
    # la facture est figée : changer la langue du devis ne la change pas
    client.put(f"/devis/{d['id']}", json={**d, "langue": "it", "statut": "brouillon"}, headers=auth(token))
    assert "FACTURA" in plat(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content)


def test_avoir_bilingue_avec_motif_traduit(client, traducteur):
    token = inscrire(client)
    d = pret(client, token, langue="en")
    f = emettre(client, token, d["id"]).json()
    av = client.post(f"/factures/{f['id']}/avoir", json={"motif": "Erreur de quantité"}, headers=auth(token)).json()
    texte = plat(client.get(f"/factures/{av['id']}/pdf", headers=auth(token)).content)
    assert "AVOIR" in texte and "CREDIT NOTE" in texte and "EN: Erreur de quantité" in texte


def test_email_bilingue(client, traducteur, boite):  # noqa: F811 (fixture importée)
    token = inscrire(client)
    d = pret(client, token, langue="en")
    r = client.post(f"/devis/{d['id']}/envoyer", json={"email": "client@exemple.fr", "copie": False}, headers=auth(token))
    assert r.status_code == 200, r.text
    (destinataire, sujet, corps), _ = boite[0]
    assert sujet.startswith("Devis / Quote ")
    assert "Veuillez trouver ci-joint" in corps and "Please find attached our quote" in corps
    assert "(in French)" in corps


def test_toutes_les_langues_ont_tous_les_textes():
    for cle, traductions in langues.TEXTES.items():
        assert set(traductions) == set(langues.LANGUES) - {"fr"}, cle
    assert set(langues._RETRACTATION) == set(langues.LANGUES) - {"fr"}
