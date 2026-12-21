"""Factur-X : le PDF de chaque facture porte son XML (CII, profil EN 16931), conforme au schéma officiel."""
from facturx import get_xml_from_pdf, xml_check_xsd
from lxml import etree

from app.services import facturx
from tests.en16931 import violations
from tests.test_auth import auth, inscrire
from tests.test_factures import emettre
from tests.test_pdf_envoi import pret

NS = facturx.NS


def xml_du_pdf(client, token, facture_id):
    r = client.get(f"/factures/{facture_id}/pdf", headers=auth(token))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    nom, xml = get_xml_from_pdf(r.content, check_xsd=True)
    assert nom == "factur-x.xml"
    xml_check_xsd(xml, flavor="factur-x", level="en16931")
    assert violations(xml) == []  # règles métier officielles (Schematron EN 16931)
    arbre = etree.fromstring(xml)
    regles_de_calcul(arbre)
    return arbre


def regles_de_calcul(x):
    """Règles de calcul EN 16931 (le schéma XSD ne vérifie que la structure)."""
    n = lambda chemin: [float(v) for v in lire(x, chemin)]  # noqa: E731
    lignes = n("//ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount")
    (total_lignes,), (base,), (tva,), (ttc,), (du,) = (n(f"//ram:{b}") for b in (
        "LineTotalAmount[parent::ram:SpecifiedTradeSettlementHeaderMonetarySummation]", "TaxBasisTotalAmount",
        "TaxTotalAmount", "GrandTotalAmount", "DuePayableAmount"))
    paye = sum(n("//ram:TotalPrepaidAmount"))
    assert round(sum(lignes), 2) == total_lignes == base  # BR-CO-10, BR-CO-13
    assert round(sum(n("//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:CalculatedAmount")), 2) == tva  # BR-CO-14
    assert round(base + tva, 2) == ttc  # BR-CO-15
    assert round(ttc - paye, 2) == du  # BR-CO-16
    for t in x.xpath("//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", namespaces=NS):  # BR-S-08
        taux = t.findtext("ram:RateApplicablePercent", namespaces=NS)
        a_ce_taux = [float(l.findtext(".//ram:LineTotalAmount", namespaces=NS))
                     for l in x.xpath("//ram:IncludedSupplyChainTradeLineItem", namespaces=NS)
                     if l.findtext(".//ram:RateApplicablePercent", namespaces=NS) == taux]
        assert round(sum(a_ce_taux), 2) == float(t.findtext("ram:BasisAmount", namespaces=NS))


def lire(arbre, chemin):
    return [e.text for e in arbre.xpath(chemin, namespaces=NS)]


def test_facture_avec_ses_donnees(client):
    token = inscrire(client)
    d = pret(client, token)
    f = emettre(client, token, d["id"], client_siren="732 829 320").json()
    x = xml_du_pdf(client, token, f["id"])
    assert lire(x, "//rsm:ExchangedDocument/ram:ID") == [f["numero"]]
    assert lire(x, "//rsm:ExchangedDocument/ram:TypeCode") == ["380"]
    assert lire(x, "//ram:SellerTradeParty/ram:SpecifiedLegalOrganization/ram:ID") == ["732829320"]
    assert lire(x, "//ram:BuyerTradeParty/ram:SpecifiedLegalOrganization/ram:ID") == ["732829320"]
    assert lire(x, "//ram:SellerTradeParty/ram:PostalTradeAddress/ram:PostcodeCode") == ["31140"]
    assert lire(x, "//ram:GrandTotalAmount") == [f"{f['total_ttc']:.2f}"]
    assert lire(x, "//ram:TaxBasisTotalAmount") == [f"{f['total_ht']:.2f}"]
    assert len(x.xpath("//ram:IncludedSupplyChainTradeLineItem", namespaces=NS)) == len(f["lignes"])
    # TVA par taux : la somme des bases fait le total HT
    bases = [float(b) for b in lire(x, "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:BasisAmount")]
    assert round(sum(bases), 2) == f["total_ht"]


def test_acompte_puis_facture_et_avoir(client):
    token = inscrire(client)
    d = pret(client, token)
    a = client.post(f"/factures/acompte/{d['id']}", json={"pourcentage": 30}, headers=auth(token)).json()
    assert lire(xml_du_pdf(client, token, a["id"]), "//rsm:ExchangedDocument/ram:TypeCode") == ["386"]

    f = emettre(client, token, d["id"]).json()
    x = xml_du_pdf(client, token, f["id"])
    assert lire(x, "//ram:TotalPrepaidAmount") == [f"{a['total_ttc']:.2f}"]
    assert float(lire(x, "//ram:DuePayableAmount")[0]) == round(f["total_ttc"] - a["total_ttc"], 2)
    assert any(a["numero"] in n for n in lire(x, "//ram:IncludedNote/ram:Content"))

    av = client.post(f"/factures/{f['id']}/avoir", json={"motif": "Erreur de quantité"}, headers=auth(token)).json()
    x = xml_du_pdf(client, token, av["id"])
    assert lire(x, "//rsm:ExchangedDocument/ram:TypeCode") == ["381"]
    assert lire(x, "//ram:InvoiceReferencedDocument/ram:IssuerAssignedID") == [f["numero"]]
    assert float(lire(x, "//ram:GrandTotalAmount")[0]) > 0  # un avoir s'écrit en positif, son type dit le sens


def test_franchise_de_tva(client):
    token = inscrire(client)
    from tests.test_pdf_envoi import PROFIL
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    d = pret(client, token, taux_tva=0)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    f = emettre(client, token, d["id"]).json()
    x = xml_du_pdf(client, token, f["id"])
    assert set(lire(x, "//ram:ApplicableTradeTax/ram:CategoryCode")) == {"E"}
    assert lire(x, "//ram:ExemptionReasonCode") == ["VATEX-FR-FRANCHISE"]
    assert lire(x, "//ram:ExemptionReason") == ["TVA non applicable, art. 293 B du CGI"]  # facture de 2026

    # Sans n° de TVA : la facture reste possible (franchise), mais sans Factur-X plutôt qu'un fichier refusé
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True, "tva_intracom": ""}, headers=auth(token))
    d2 = pret(client, token, taux_tva=0)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True, "tva_intracom": ""}, headers=auth(token))
    f2 = emettre(client, token, d2["id"]).json()
    pdf = client.get(f"/factures/{f2['id']}/pdf", headers=auth(token)).content
    assert pdf.startswith(b"%PDF") and get_xml_from_pdf(pdf)[1] is False


def test_facture_sans_numero_de_tva_refusee(client):
    token = inscrire(client)
    from tests.test_pdf_envoi import PROFIL
    d = pret(client, token)
    client.put("/entreprise", json={**PROFIL, "tva_intracom": ""}, headers=auth(token))
    r = emettre(client, token, d["id"])
    assert r.status_code == 409 and "TVA intracommunautaire" in r.json()["detail"]


def test_mention_de_franchise_selon_la_date():
    from datetime import date

    from app.services.entreprise import mention_franchise
    assert mention_franchise(date(2026, 12, 31)) == "TVA non applicable, art. 293 B du CGI"
    assert mention_franchise(date(2027, 1, 1)) == "TVA non applicable, art. L. 223-3 du CIBS"


def test_unites_et_adresse_du_client():
    assert facturx.unite("h") == "HUR" and facturx.unite("m²") == "MTK" and facturx.unite("Forfait") == "LS"
    assert facturx.unite("bidule") == "C62"
    racine = etree.Element("r")
    facturx._adresse(racine, "8 avenue des Lilas, 31000 Toulouse")
    assert [e.text for e in racine[0]] == ["31000", "8 avenue des Lilas", "Toulouse", "FR"]


def test_pdf_a3_polices_embarquees_et_profil_de_couleur(client):
    """Ce que PDF/A-3 exige et qu'on peut vérifier ici ; la CI passe en plus chaque facture à veraPDF."""
    import io
    import os

    from pypdf import PdfReader

    token = inscrire(client)
    d = pret(client, token)
    a = client.post(f"/factures/acompte/{d['id']}", json={"pourcentage": 30}, headers=auth(token)).json()
    f = emettre(client, token, d["id"]).json()
    av = client.post(f"/factures/{f['id']}/avoir", json={"motif": "Erreur"}, headers=auth(token)).json()
    for nom, facture in (("acompte", a), ("facture", f), ("avoir", av)):
        pdf = client.get(f"/factures/{facture['id']}/pdf", headers=auth(token)).content
        if os.environ.get("FACTURES_PDF"):  # dossier où la CI récupère les PDF pour veraPDF
            os.makedirs(os.environ["FACTURES_PDF"], exist_ok=True)
            open(os.path.join(os.environ["FACTURES_PDF"], f"{nom}.pdf"), "wb").write(pdf)
        racine = PdfReader(io.BytesIO(pdf)).trailer["/Root"]
        assert [o.get_object()["/S"] for o in racine["/OutputIntents"]] == ["/GTS_PDFA1"]
        assert "<pdfaid:part>3</pdfaid:part>" in racine["/Metadata"].get_object().get_data().decode()
        for page in PdfReader(io.BytesIO(pdf)).pages:
            for police in page["/Resources"]["/Font"].values():
                p = police.get_object()
                desc = p.get("/FontDescriptor") or p["/DescendantFonts"][0].get_object()["/FontDescriptor"]
                assert "/FontFile2" in desc.get_object(), f"police non embarquée : {p.get('/BaseFont')}"
