"""PDF du devis, mis en page par le code (pas par l'IA) avec ReportLab.

Mentions communes : identité et immatriculation de l'entreprise, date et durée de validité, gratuité,
détail HT des prestations, TVA, total TTC, délai d'exécution, conditions de paiement, assurance
professionnelle si elle est renseignée, et la zone de signature du client.
Selon le métier (app/metiers.py) : pour le bâtiment, assurance décennale avec la zone couverte, gestion
des déchets et mention « Devis reçu avant l'exécution des travaux ».
Avec une clientèle de particuliers : médiateur de la consommation et délai de rétractation.
"""
import io
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.metiers import profil
from app.services import polices
from app.services.entreprise import mention_franchise
from app.services.langues import Bilingue

PARIS = ZoneInfo("Europe/Paris")

ENCRE = colors.HexColor("#0f172a")
DOUX = colors.HexColor("#475569")
BORDURE = colors.HexColor("#cbd5e1")
FOND = colors.HexColor("#f1f5f9")
PRIMAIRE = colors.HexColor("#1d4ed8")

MARGE = 16 * mm
LARGEUR = A4[0] - 2 * MARGE

STYLE = ParagraphStyle("normal", fontName=polices.NORMAL, fontSize=9, leading=12, textColor=ENCRE)
PETIT = ParagraphStyle("petit", parent=STYLE, fontSize=7.5, leading=10, textColor=DOUX)
GRAS = ParagraphStyle("gras", parent=STYLE, fontName=polices.GRAS)
TITRE = ParagraphStyle("titre", parent=STYLE, fontName=polices.GRAS, fontSize=20, leading=24, textColor=PRIMAIRE, alignment=TA_RIGHT)
DROITE = ParagraphStyle("droite", parent=STYLE, alignment=TA_RIGHT)
SOUS_TITRE = ParagraphStyle("sous_titre", parent=TITRE, fontSize=11, leading=14, textColor=colors.HexColor("#64748b"))
SECTION = ParagraphStyle("section", parent=GRAS, fontSize=9.5, spaceBefore=5, spaceAfter=2)


def montant(euros: float) -> str:
    """1240.5 → « 1 240,50 € » (espaces insécables, lisibles par la police du PDF)."""
    return f"{euros:,.2f}".replace(",", " ").replace(".", ",") + " €"


def nombre(n: float) -> str:
    return (f"{n:.3f}".rstrip("0").rstrip(".")).replace(".", ",")


def texte(s: str | None) -> str:
    """Texte saisi par l'utilisateur → texte sûr pour un Paragraph (balises neutralisées, espaces fines remplacées)."""
    return escape((s or "").replace(" ", " ").replace(" ", " ")).replace("\n", "<br/>")


def p(contenu: str, style=STYLE) -> Paragraph:
    return Paragraph(polices.lisible(contenu), style)


def denomination(nom: str | None, forme: str | None) -> str:
    """Un entrepreneur individuel doit faire suivre (ou précéder) son nom de « EI » sur ses devis et factures."""
    nom = (nom or "").strip()
    deja = " ei" in f" {nom.lower()} " or nom.lower().startswith("ei ") or "entrepreneur individuel" in nom.lower()
    return f"{nom} EI" if (forme or "").upper().startswith("EI") and not deja else nom


FORMULAIRE_RETRACTATION = (
    "<b>Formulaire de rétractation</b> (à compléter et renvoyer uniquement si vous souhaitez vous rétracter du contrat)<br/>"
    "À l'attention de {entreprise} :<br/>"
    "Je/Nous (*) vous notifie/notifions (*) par la présente ma/notre (*) rétractation du contrat portant sur la vente du "
    "bien (*) / pour la prestation de services (*) ci-dessous :<br/>"
    "Commandé le (*) / reçu le (*) : ............................<br/>"
    "Nom du (des) consommateur(s) : ............................<br/>"
    "Adresse du (des) consommateur(s) : ............................<br/>"
    "Signature du (des) consommateur(s) (uniquement en cas de notification sur papier) :<br/><br/>"
    "Date : ................<br/>"
    "(*) Rayez la mention inutile."
)


FRANCAIS = Bilingue("fr")


def tableau_lignes(lignes: list[tuple], L: Bilingue = FRANCAIS) -> Table:
    """lignes : [(libellé, quantité, unité, prix unitaire HT en centimes, total HT en centimes, taux de TVA)].
    Une colonne TVA n'apparaît que si les lignes n'ont pas toutes le même taux."""
    plusieurs = len({l[5] for l in lignes}) > 1
    entetes = [p(L.b("<b>Désignation</b>", "designation", "7")), p(L.b("<b>Qté</b>", "qte", "7"), DROITE),
               p(L.b("<b>Unité</b>", "unite", "7")), p(L.b("<b>Prix unit. HT</b>", "pu", "7"), DROITE)]
    entetes += [p(L.b("<b>TVA</b>", "tva", "7"), DROITE)] if plusieurs else []
    entetes += [p(L.b("<b>Total HT</b>", "total_ht", "7"), DROITE)]
    contenu = [entetes]
    for libelle, quantite, unite, pu, total, taux in lignes:
        rang = [p(L.libre(libelle, texte(libelle), "8")), p(nombre(quantite), DROITE), p(L.unite(unite, texte(unite))),
                p(montant(pu / 100), DROITE)]
        rang += [p(f"{nombre(taux)} %", DROITE)] if plusieurs else []
        rang += [p(montant(total / 100), DROITE)]
        contenu.append(rang)
    largeurs = [0.42, 0.08, 0.10, 0.15, 0.10, 0.15] if plusieurs else [0.48, 0.09, 0.11, 0.16, 0.16]
    tableau = Table(contenu, colWidths=[LARGEUR * x for x in largeurs], repeatRows=1)
    tableau.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FOND), ("LINEBELOW", (0, 0), (-1, 0), 0.8, ENCRE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, BORDURE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return tableau


def bloc_totaux(total_ht: float, detail: list, total_ttc: float, franchise: bool, mention_exoneration: str | None, jour: date,
                libelle_ttc: str = "Total TTC", lignes_en_plus: list | None = None, L: Bilingue = FRANCAIS,
                cle_ttc: str = "ttc") -> list:
    """Totaux avec la TVA détaillée par taux. detail : [(taux, base HT, TVA)] en euros."""
    lignes_totaux = [[p(L.b("Total HT", "total_ht", "7")), p(montant(total_ht), DROITE)]]
    if franchise:
        lignes_totaux.append([p(L.b("TVA", "tva", "7")), p(L.b("non applicable", "non_applicable", "7"), DROITE)])
    elif len(detail) == 1:
        taux, _, tva = detail[0]
        lignes_totaux.append([p(L.b(f"TVA {nombre(taux)} %", "tva_taux", "7", t=nombre(taux))), p(montant(tva), DROITE)])
    else:
        for taux, base, tva in detail:
            lignes_totaux.append([p(L.b(f"TVA {nombre(taux)} % sur {montant(base)}", "tva_sur", "7", t=nombre(taux), b=montant(base))),
                                  p(montant(tva), DROITE)])
    lignes_totaux.append([p(L.b(f"<b>{libelle_ttc}</b>", cle_ttc, "7")), p(f"<b>{montant(total_ttc)}</b>", DROITE)])
    lignes_totaux += lignes_en_plus or []
    tableau = Table(lignes_totaux, colWidths=[LARGEUR * 0.30, LARGEUR * 0.18], hAlign="RIGHT")
    indice_ttc = len(lignes_totaux) - 1 - len(lignes_en_plus or [])
    tableau.setStyle(TableStyle([
        ("LINEABOVE", (0, indice_ttc), (-1, indice_ttc), 0.8, ENCRE), ("BACKGROUND", (0, indice_ttc), (-1, indice_ttc), FOND),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    bloc = [tableau]
    if franchise:
        bloc += [Spacer(1, 1.5 * mm), p(L.b(mention_franchise(jour), "franchise", "7"), DROITE)]
    elif mention_exoneration and any(taux == 0 for taux, _, _ in detail):
        bloc += [Spacer(1, 1.5 * mm), p(L.libre(mention_exoneration, texte(mention_exoneration), "7"), DROITE)]
    return bloc


def assurance(metier, nom, coordonnees, contrat, zone, L: Bilingue = FRANCAIS) -> str:
    """Phrase sur l'assurance professionnelle (vide si aucun assureur n'est renseigné), avec sa traduction."""
    if not (nom or "").strip():
        return ""
    assureur = texte(nom) + (f" ({texte(coordonnees)})" if coordonnees else "")
    phrase = f"{metier.assurance[0].upper()}{metier.assurance[1:]} souscrite auprès de {assureur}"
    traduite = L.cle("assurance_aupres", a=L.cle("assurance_decennale" if metier.zone_assurance else "assurance_rc"), nom=assureur)
    if contrat:
        phrase += f", contrat n° {texte(contrat)}"
        traduite += L.cle("assurance_contrat", c=texte(contrat))
    if metier.zone_assurance and zone:
        phrase += f", couvrant les travaux réalisés en {texte(zone)}"
        traduite += L.cle("assurance_zone", z=texte(zone))
    phrase += "."
    return phrase + (f'<br/><font color="#64748b"><i>{traduite}.</i></font>' if L.actif else "")


def generer(devis, entreprise, totaux, logo: bytes | None, valeur, total_ligne, taux_ligne,
            apercu: list[str] | None = None, langue: Bilingue = FRANCAIS) -> bytes:
    """devis : modèle Devis ; totaux : schéma Totaux ; valeur(entreprise, champ) donne la valeur ou le défaut ;
    total_ligne(ligne) en centimes et taux_ligne(devis, ligne) (les mêmes calculs que l'API) ;
    apercu : problèmes à afficher en filigrane."""
    L = langue
    tampon = io.BytesIO()
    date_devis = (devis.updated_at or devis.created_at or datetime.now(timezone.utc)).date()
    validite = int(valeur(entreprise, "validite_jours") or 30)
    franchise = bool(valeur(entreprise, "franchise_tva"))
    metier = profil(valeur(entreprise, "metier"))
    particuliers = bool(valeur(entreprise, "clients_particuliers"))

    pied = " · ".join(
        x for x in [
            entreprise.nom,
            entreprise.forme_juridique,
            f"capital {entreprise.capital}" if entreprise.capital else "",
            f"SIRET {entreprise.siret}" if entreprise.siret else "",
            entreprise.immatriculation,
            f"TVA intracom. {entreprise.tva_intracom}" if entreprise.tva_intracom and not franchise else "",
        ] if x
    )

    def decor(canvas, doc):
        canvas.saveState()
        canvas.setFont(polices.NORMAL, 7)
        canvas.setFillColor(DOUX)
        canvas.drawString(MARGE, 8 * mm, polices.lisible(pied)[:160])
        canvas.drawRightString(A4[0] - MARGE, 8 * mm, f"{L.slash('Devis', 'devis_court')} {devis.numero} · page {doc.page}")
        if apercu is not None:
            # Filigrane : un aperçu incomplet ne doit jamais passer pour le vrai devis
            canvas.setFillColor(colors.Color(0.86, 0.15, 0.15, alpha=0.13))
            canvas.setFont(polices.GRAS, 64)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "APERÇU")
            canvas.setFont(polices.GRAS, 20)
            canvas.drawCentredString(0, -28, "document non valable")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        tampon, pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=14 * mm, bottomMargin=15 * mm,
        title=f"Devis {devis.numero}", author=entreprise.nom, subject=devis.titre, creator="Dicto",
    )
    elements: list = []
    if apercu:
        alerte = Table([[p("<b>Aperçu : à compléter avant envoi</b><br/>" + "<br/>".join("• " + texte(x) for x in apercu))]], colWidths=[LARGEUR])
        alerte.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#dc2626")), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef2f2")), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        elements += [alerte, Spacer(1, 5 * mm)]

    # ---------- En-tête : entreprise à gauche, titre à droite ----------
    bloc_entreprise: list = []
    if logo:
        image = Image(io.BytesIO(logo))
        ratio = min(45 * mm / image.imageWidth, 20 * mm / image.imageHeight)
        image.drawWidth, image.drawHeight = image.imageWidth * ratio, image.imageHeight * ratio
        image.hAlign = "LEFT"
        bloc_entreprise += [image, Spacer(1, 3 * mm)]
    coordonnees = [
        f"<font size=11><b>{texte(denomination(entreprise.nom, entreprise.forme_juridique))}</b></font>",
        texte(entreprise.adresse),
        texte(" ".join(x for x in [entreprise.code_postal, entreprise.ville] if x)),
        texte(entreprise.telephone),
        texte(entreprise.email_contact),
    ]
    bloc_entreprise.append(p("<br/>".join(c for c in coordonnees if c)))

    bloc_titre = [
        p("DEVIS", TITRE),
        *([p(L.cle("devis"), SOUS_TITRE)] if L.actif else []),
        p(f"<b>N° {texte(devis.numero)}</b>", DROITE),
        p(L.b(f"Date : {date_devis.strftime('%d/%m/%Y')}", "date", "7", d=date_devis.strftime('%d/%m/%Y')), DROITE),
        p(L.b(f"Valable jusqu'au {(date_devis + timedelta(days=validite)).strftime('%d/%m/%Y')} ({validite} jours)", "valable", "7",
              d=(date_devis + timedelta(days=validite)).strftime('%d/%m/%Y'), n=validite), DROITE),
        p(L.b("Devis gratuit", "gratuit", "7") if valeur(entreprise, "devis_gratuit") else L.b("Devis payant", "payant", "7"), DROITE),
    ]
    entete = Table([[bloc_entreprise, bloc_titre]], colWidths=[LARGEUR * 0.55, LARGEUR * 0.45])
    entete.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    elements += [entete, Spacer(1, 5 * mm)]

    # ---------- Client et chantier ----------
    client = [p(f"<b>{L.slash('Client', 'client')}</b>", PETIT), p(f"<b>{texte(devis.client_nom)}</b>")]
    if devis.client_email:
        client.append(p(texte(devis.client_email)))
    chantier = [p(f"<b>{L.slash(metier.lieu, metier.lieu)}</b>", PETIT), p(texte(devis.client_adresse) or "—")]
    bloc_client = Table([[client, chantier]], colWidths=[LARGEUR / 2, LARGEUR / 2])
    bloc_client.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, BORDURE), ("LINEAFTER", (0, 0), (0, 0), 0.6, BORDURE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements += [bloc_client, Spacer(1, 4 * mm)]
    elements.append(p(L.libre(devis.titre, f"<b>{L.slash('Objet', 'objet')} :</b> {texte(devis.titre)}")))
    if devis.delai:
        quoi = "des travaux" if metier.dechets else "de la prestation"
        cle = "debut_travaux" if metier.dechets else "debut_prestation"
        elements.append(p(L.libre(devis.delai, f"<b>{L.slash(f'Date de début et durée {quoi}', cle)} :</b> {texte(devis.delai)}")))
    elements.append(Spacer(1, 3 * mm))

    # ---------- Lignes ----------
    elements += [tableau_lignes([
        (l.libelle, l.quantite, l.unite, l.prix_unitaire_centimes, total_ligne(l), taux_ligne(devis, l)) for l in devis.lignes
    ], L), Spacer(1, 3 * mm)]

    # ---------- Totaux ----------
    detail = [(t.taux, t.base_ht, t.tva) for t in totaux.detail_tva]
    elements += [KeepTogether(bloc_totaux(totaux.total_ht, detail, totaux.total_ttc, franchise, devis.mention_exoneration, date_devis, L=L)),
                 Spacer(1, 3 * mm)]

    # ---------- Conditions et mentions ----------
    paiement = valeur(entreprise, "conditions_paiement")
    conditions = [
        p(L.slash("Conditions", "conditions"), SECTION),
        p(L.libre(paiement, f"<b>{L.slash('Paiement', 'paiement')} :</b> {texte(paiement)}")),
        p(L.b(f"<b>Validité :</b> ce devis est valable {validite} jours à compter de sa date.", "validite", n=validite)),
    ]
    if not devis.delai and particuliers:
        quoi = "les travaux sont réalisés" if metier.dechets else "la prestation est réalisée"
        conditions.append(p(L.b(f"<b>Délai :</b> à défaut de date convenue, {quoi} au plus tard 30 jours après la signature du devis.",
                                "delai_travaux" if metier.dechets else "delai_prestation")))
    if metier.dechets:
        dechets = valeur(entreprise, "gestion_dechets")
        conditions.append(p(L.libre(dechets, f"<b>{L.slash('Gestion des déchets', 'dechets')} :</b> {texte(dechets)}")))

    mentions = []
    texte_assurance = assurance(
        metier, entreprise.assurance_nom, entreprise.assurance_coordonnees, entreprise.assurance_contrat,
        valeur(entreprise, "assurance_zone"), L,
    )
    if texte_assurance:
        mentions.append(p(texte_assurance, PETIT))
    if particuliers and entreprise.mediateur_nom:
        mediateur = f"En cas de litige, le client consommateur peut recourir gratuitement au médiateur de la consommation : {texte(entreprise.mediateur_nom)}"
        qui = texte(entreprise.mediateur_nom) + (f" ({texte(entreprise.mediateur_site)})" if entreprise.mediateur_site else "")
        mediateur += f" ({texte(entreprise.mediateur_site)})." if entreprise.mediateur_site else "."
        mentions.append(p(L.b(mediateur, "mediateur", m=qui + "."), PETIT))
    if particuliers:
        mentions.append(p(L.b("Client consommateur, devis signé hors de l'établissement de l'entreprise (à son domicile par exemple) : "
                          "il dispose d'un délai de rétractation de 14 jours à compter de la signature (articles L. 221-18 et "
                          "suivants du Code de la consommation), avec le formulaire ci-dessous, et aucun paiement ne peut "
                          "lui être demandé avant 7 jours (article L. 221-10).", "retractation"), PETIT))
    if mentions:
        conditions += [p(L.slash("Mentions légales", "mentions"), SECTION), *mentions]
    if L.actif:
        conditions += [Spacer(1, 2 * mm), p(L.b("Le français fait foi ; la traduction est donnée pour information.", "traduction"), PETIT)]
    elements += conditions + [Spacer(1, 4 * mm)]

    # ---------- Signature ----------
    case = Table(
        [[
            [p(L.b("<b>Bon pour accord du client</b>", "bon_accord", "7")),
             p(L.b(f"Accepté en ligne le {devis.signe_le.astimezone(PARIS).strftime('%d/%m/%Y à %H:%M')} par "
                   f"<b>{texte(devis.signe_par)}</b>, avec la mention « {metier.mention_accord} » "
                   f"(signature électronique simple ; adresse IP {texte(devis.signe_ip)}).", "accepte_en_ligne",
                   d=devis.signe_le.astimezone(PARIS).strftime('%d/%m/%Y'), h=devis.signe_le.astimezone(PARIS).strftime('%H:%M'),
                   nom=texte(devis.signe_par), m=metier.mention_accord, ip=texte(devis.signe_ip)), PETIT)
             if getattr(devis, "signe_le", None) else
             p(L.b(f"Mention manuscrite « {metier.mention_accord} », date et signature :", "mention_manuscrite",
                   m=metier.mention_accord), PETIT)],
            [p(L.b(f"<b>Pour {texte(denomination(entreprise.nom, entreprise.forme_juridique))}</b>", "pour", "7",
                   nom=texte(denomination(entreprise.nom, entreprise.forme_juridique)))),
             p(L.b("Date et signature :", "date_signature"), PETIT)],
        ]],
        colWidths=[LARGEUR / 2, LARGEUR / 2], rowHeights=[(36 if L.actif else 30) * mm],
    )
    case.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, BORDURE), ("LINEAFTER", (0, 0), (0, 0), 0.6, BORDURE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(KeepTogether(case))
    if particuliers:
        adresse_entreprise = ", ".join(x for x in [
            entreprise.adresse, " ".join(y for y in [entreprise.code_postal, entreprise.ville] if y), entreprise.email_contact,
        ] if x)
        nom_complet = denomination(entreprise.nom, entreprise.forme_juridique)
        destinataire = texte(f"{nom_complet}, {adresse_entreprise}")
        contenu = [[p(FORMULAIRE_RETRACTATION.format(entreprise=destinataire), PETIT)]]
        if L.actif:
            contenu.append([p(f'<font color="#64748b"><i>{L.formulaire(destinataire)}</i></font>', PETIT)])
        formulaire = Table(contenu, colWidths=[LARGEUR])
        formulaire.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, BORDURE), ("LINEABOVE", (0, 0), (-1, 0), 0.6, BORDURE, None, (2, 2)),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))
        elements += [Spacer(1, 5 * mm), p(f"- - - - - - - - - - - -  {L.slash('à découper', 'a_decouper')}  - - - - - - - - - - - -", PETIT), KeepTogether(formulaire)]

    doc.build(elements, onFirstPage=decor, onLaterPages=decor)
    return tampon.getvalue()
