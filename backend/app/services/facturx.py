"""Factur-X : la facture PDF porte aussi ses données en XML (norme CII, profil EN 16931), lisibles par les logiciels
comptables et les plateformes agréées de la facturation électronique.

Obligation en France : réception pour toutes les entreprises depuis le 1er septembre 2026, émission pour les PME,
TPE et micro-entreprises au 1er septembre 2027, via une plateforme agréée. Factur-X est l'un des trois formats
acceptés ; la transmission par une plateforme agréée reste à brancher.

Le XML est construit ici à partir des informations figées sur la facture (jamais des valeurs actuelles de
l'entreprise), vérifié contre le schéma officiel, puis joint au PDF par la bibliothèque factur-x (pièce jointe
et métadonnées PDF/A-3). Le PDF embarque ses polices (services/polices.py) et déclare un profil de couleur sRGB.
Les tests vérifient le XML contre le Schematron officiel EN 16931 ; la CI contrôle le PDF/A-3 avec veraPDF.
"""
import io
import re
from datetime import date
from functools import lru_cache

from facturx import generate_from_binary, xml_check_xsd
from lxml import etree
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    StreamObject,
    TextStringObject,
)

from app.services.entreprise import mention_franchise

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
}
PROFIL = "urn:cen.eu:en16931:2017"
NIVEAU = "en16931"

# Type de document (UNTDID 1001)
TYPES = {"facture": "380", "acompte": "386", "avoir": "381"}

# Unités (UN/ECE Recommandation 20) ; inconnue : « unité » (C62)
UNITES = {
    "u": "C62", "unite": "C62", "unité": "C62", "pce": "C62", "piece": "C62", "pièce": "C62",
    "forfait": "LS", "ens": "LS", "ensemble": "LS",
    "h": "HUR", "heure": "HUR", "heures": "HUR", "j": "DAY", "jour": "DAY", "jours": "DAY", "mois": "MON",
    "m": "MTR", "ml": "MTR", "m²": "MTK", "m2": "MTK", "m³": "MTQ", "m3": "MTQ",
    "kg": "KGM", "t": "TNE", "l": "LTR", "litre": "LTR",
}

CODE_FRANCHISE = "VATEX-FR-FRANCHISE"  # code d'exonération de l'extension française de la norme


class FacturXImpossible(Exception):
    """Le XML ne respecte pas le schéma : on ne joint rien plutôt qu'un fichier faux."""


def _e(parent, balise: str, texte: str | None = None, **attributs) -> etree._Element:
    prefixe, nom = balise.split(":")
    el = etree.SubElement(parent, f"{{{NS[prefixe]}}}{nom}", **attributs)
    if texte is not None:
        el.text = texte
    return el


def _date(parent, balise: str, d: date, espace: str = "udt") -> None:
    conteneur = _e(parent, balise)
    _e(conteneur, f"{espace}:DateTimeString", d.strftime("%Y%m%d"), format="102")


def _montant(centimes: int) -> str:
    return f"{abs(centimes) / 100:.2f}"


def _taux(t: float) -> str:
    return f"{t:.2f}"


def unite(texte: str) -> str:
    return UNITES.get((texte or "").strip().lower().rstrip("."), "C62")


def categorie(taux: float, franchise: bool, mention: str | None, jour: date) -> tuple[str, str | None]:
    """Catégorie de TVA (UNTDID 5305) et motif d'exonération."""
    if franchise:
        return "E", mention_franchise(jour)
    if taux > 0:
        return "S", None
    if mention and "autoliquidation" in mention.lower():
        return "AE", mention[:100]
    return "E", (mention or "Exonération de TVA")[:100]


def autoliquidation(f) -> bool:
    """Au moins une ligne en autoliquidation (catégorie AE) : le SIREN du client est alors obligatoire (BR-AE-02)."""
    franchise = bool((f.emetteur or {}).get("franchise_tva"))
    return any(
        categorie(float(l.get("taux_tva", f.taux_tva) or 0), franchise, f.mention_exoneration, f.date_emission)[0] == "AE"
        for l in f.lignes
    )


def _adresse(parent, adresse: str, code_postal: str | None = None, ville: str | None = None) -> None:
    """Adresse postale. Celle du client est d'un seul tenant : le code postal et la ville en sont extraits."""
    a = _e(parent, "ram:PostalTradeAddress")
    if not code_postal:
        m = re.search(r"\b(\d{5})\s+([^\d,]+)$", adresse or "")
        if m:
            code_postal, ville = m.group(1), m.group(2).strip()
            adresse = adresse[: m.start()].strip(" ,")
    if code_postal:
        _e(a, "ram:PostcodeCode", code_postal)
    if adresse:
        _e(a, "ram:LineOne", adresse[:200])
    if ville:
        _e(a, "ram:CityName", ville[:100])
    _e(a, "ram:CountryID", "FR")


def _siren(siret_ou_siren: str | None) -> str | None:
    chiffres = re.sub(r"\D", "", siret_ou_siren or "")
    return chiffres[:9] if len(chiffres) >= 9 else None


def xml_cii(f, detail: list[tuple[float, float, float]], origine=None) -> bytes:
    """XML de la facture. detail : TVA par taux [(taux, base HT, TVA)] en euros, comme sur le PDF."""
    e = f.emetteur
    franchise = bool(e.get("franchise_tva"))
    if not e.get("tva_intracom"):
        # Règles BR-S-02 / BR-E-02 : sans n° de TVA du vendeur, une plateforme agréée refuserait la facture
        raise FacturXImpossible("n° de TVA intracommunautaire du vendeur manquant")
    racine = etree.Element(f"{{{NS['rsm']}}}CrossIndustryInvoice", nsmap=NS)

    contexte = _e(racine, "rsm:ExchangedDocumentContext")
    _e(_e(contexte, "ram:GuidelineSpecifiedDocumentContextParameter"), "ram:ID", PROFIL)

    doc = _e(racine, "rsm:ExchangedDocument")
    _e(doc, "ram:ID", f.numero)
    _e(doc, "ram:TypeCode", TYPES.get(f.type or "facture", "380"))
    _date(doc, "ram:IssueDateTime", f.date_emission)
    note = f.titre if f.type != "avoir" else f"Avoir : {f.motif or f.titre}"
    _e(_e(doc, "ram:IncludedNote"), "ram:Content", note[:300])
    if f.acomptes_deduits:  # les acomptes déduits, dans une note : le profil ne permet qu'une facture référencée
        deduits = ", ".join(f"{a['numero']} ({_montant(a['ttc_centimes'])} € TTC)" for a in f.acomptes_deduits)
        _e(_e(doc, "ram:IncludedNote"), "ram:Content", f"Acomptes déduits : {deduits}"[:500])

    transaction = _e(racine, "rsm:SupplyChainTradeTransaction")
    for i, l in enumerate(f.lignes, 1):
        taux = float(l.get("taux_tva", f.taux_tva) or 0)
        code, _ = categorie(taux, franchise, f.mention_exoneration, f.date_emission)
        ligne = _e(transaction, "ram:IncludedSupplyChainTradeLineItem")
        _e(_e(ligne, "ram:AssociatedDocumentLineDocument"), "ram:LineID", str(i))
        _e(_e(ligne, "ram:SpecifiedTradeProduct"), "ram:Name", (l["libelle"] or "Prestation")[:200])
        accord = _e(ligne, "ram:SpecifiedLineTradeAgreement")
        _e(_e(accord, "ram:NetPriceProductTradePrice"), "ram:ChargeAmount", _montant(l["prix_unitaire_centimes"]))
        _e(_e(ligne, "ram:SpecifiedLineTradeDelivery"), "ram:BilledQuantity", f"{abs(float(l['quantite'])):.4f}",
           unitCode=unite(l.get("unite", "")))
        reglement = _e(ligne, "ram:SpecifiedLineTradeSettlement")
        tva = _e(reglement, "ram:ApplicableTradeTax")
        _e(tva, "ram:TypeCode", "VAT")
        _e(tva, "ram:CategoryCode", code)
        _e(tva, "ram:RateApplicablePercent", _taux(0 if franchise else taux))
        _e(_e(reglement, "ram:SpecifiedTradeSettlementLineMonetarySummation"), "ram:LineTotalAmount",
           _montant(l["total_centimes"]))

    accord = _e(transaction, "ram:ApplicableHeaderTradeAgreement")
    vendeur = _e(accord, "ram:SellerTradeParty")
    _e(vendeur, "ram:Name", (e.get("nom") or "")[:200])
    siren = _siren(e.get("siret"))
    if siren:
        _e(_e(vendeur, "ram:SpecifiedLegalOrganization"), "ram:ID", siren, schemeID="0002")
    _adresse(vendeur, e.get("adresse") or "", e.get("code_postal"), e.get("ville"))
    if e.get("email_contact"):
        _e(_e(vendeur, "ram:URIUniversalCommunication"), "ram:URIID", e["email_contact"], schemeID="EM")
    if e.get("tva_intracom"):  # aussi en franchise : la norme exige un identifiant TVA du vendeur (BR-E-02)
        _e(_e(vendeur, "ram:SpecifiedTaxRegistration"), "ram:ID", e["tva_intracom"].replace(" ", ""), schemeID="VA")
    acheteur = _e(accord, "ram:BuyerTradeParty")
    _e(acheteur, "ram:Name", (f.client_nom or "Client")[:200])
    siren_client = _siren(f.client_siren)
    if siren_client:
        _e(_e(acheteur, "ram:SpecifiedLegalOrganization"), "ram:ID", siren_client, schemeID="0002")
    _adresse(acheteur, f.client_adresse or "")
    if f.client_email:
        _e(_e(acheteur, "ram:URIUniversalCommunication"), "ram:URIID", f.client_email, schemeID="EM")

    livraison = _e(transaction, "ram:ApplicableHeaderTradeDelivery")
    _date(_e(livraison, "ram:ActualDeliverySupplyChainEvent"), "ram:OccurrenceDateTime", f.date_execution)

    reglement = _e(transaction, "ram:ApplicableHeaderTradeSettlement")
    _e(reglement, "ram:InvoiceCurrencyCode", "EUR")
    for taux, base, montant_tva in detail:
        code, motif = categorie(taux, franchise, f.mention_exoneration, f.date_emission)
        tva = _e(reglement, "ram:ApplicableTradeTax")
        _e(tva, "ram:CalculatedAmount", f"{abs(montant_tva):.2f}")
        _e(tva, "ram:TypeCode", "VAT")
        if motif:
            _e(tva, "ram:ExemptionReason", motif)
        _e(tva, "ram:BasisAmount", f"{abs(base):.2f}")
        _e(tva, "ram:CategoryCode", code)
        if franchise:
            _e(tva, "ram:ExemptionReasonCode", CODE_FRANCHISE)
        _e(tva, "ram:RateApplicablePercent", _taux(0 if franchise else taux))
    if f.type != "avoir":
        termes = _e(reglement, "ram:SpecifiedTradePaymentTerms")
        _date(termes, "ram:DueDateDateTime", f.date_echeance)
    total = _e(reglement, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    deja_paye = sum(a["ttc_centimes"] for a in (f.acomptes_deduits or []))
    _e(total, "ram:LineTotalAmount", _montant(f.total_ht_centimes))
    _e(total, "ram:TaxBasisTotalAmount", _montant(f.total_ht_centimes))
    _e(total, "ram:TaxTotalAmount", _montant(f.total_tva_centimes), currencyID="EUR")
    _e(total, "ram:GrandTotalAmount", _montant(f.total_ttc_centimes))
    if deja_paye:
        _e(total, "ram:TotalPrepaidAmount", _montant(deja_paye))
    _e(total, "ram:DuePayableAmount", _montant(f.total_ttc_centimes - deja_paye))
    if origine is not None:  # avoir : la facture qu'il annule (une seule référence permise par le profil)
        ref = _e(reglement, "ram:InvoiceReferencedDocument")
        _e(ref, "ram:IssuerAssignedID", origine.numero)
        _date(ref, "ram:FormattedIssueDateTime", origine.date_emission, espace="qdt")

    xml = etree.tostring(racine, xml_declaration=True, encoding="UTF-8", pretty_print=True)
    try:
        xml_check_xsd(xml, flavor="factur-x", level=NIVEAU)
    except Exception as erreur:  # la bibliothèque lève des exceptions variées
        raise FacturXImpossible(str(erreur)) from erreur
    return xml


@lru_cache(maxsize=1)
def profil_srgb() -> bytes:
    """Profil de couleur sRGB (généré par LittleCMS via Pillow : aucun fichier sous licence à embarquer)."""
    from PIL import ImageCms

    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _ajouter_intention_de_sortie(pdf: bytes) -> bytes:
    """PDF/A : les couleurs RGB du document se rapportent à un profil sRGB déclaré (OutputIntent)."""
    lecteur = PdfReader(io.BytesIO(pdf))
    ecrivain = PdfWriter(clone_from=lecteur)
    icc = StreamObject()
    icc.set_data(profil_srgb())
    icc[NameObject("/N")] = NumberObject(3)
    intention = DictionaryObject({
        NameObject("/Type"): NameObject("/OutputIntent"),
        NameObject("/S"): NameObject("/GTS_PDFA1"),
        NameObject("/OutputConditionIdentifier"): TextStringObject("sRGB"),
        NameObject("/Info"): TextStringObject("sRGB IEC61966-2.1"),
        NameObject("/DestOutputProfile"): ecrivain._add_object(icc),
    })
    ecrivain._root_object[NameObject("/OutputIntents")] = ArrayObject([ecrivain._add_object(intention)])
    sortie = io.BytesIO()
    ecrivain.write(sortie)
    return sortie.getvalue()


def joindre(pdf: bytes, xml: bytes, titre: str) -> bytes:
    """PDF/A-3 : XML joint (factur-x.xml), métadonnées Factur-X, polices embarquées, profil de couleur sRGB."""
    return generate_from_binary(
        _ajouter_intention_de_sortie(pdf), xml, flavor="factur-x", level=NIVEAU, check_xsd=False, lang="fr-FR",
        pdf_metadata={"title": titre, "subject": "Facture Factur-X", "author": "Dicto", "keywords": "Factur-X"},
    )
