"""PDF de la facture, à partir des informations figées à l'émission (jamais des valeurs actuelles).

Mentions obligatoires : numéro unique et continu, date d'émission, date de la prestation, identité et
immatriculation du vendeur, identité du client (et son SIREN s'il est professionnel), nature de l'opération,
détail HT, TVA (ou franchise en base), total TTC, date d'échéance, escompte, pénalités de retard,
indemnité forfaitaire de 40 € (client professionnel), assurance professionnelle (décennale pour le bâtiment).
"""
import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, SimpleDocTemplate, Spacer, Table, TableStyle

from app.metiers import profil
from app.services.pdf_devis import (
    BORDURE, DOUX, DROITE, ENCRE, FOND, LARGEUR, MARGE, PETIT, SECTION, TITRE, assurance, denomination, montant, nombre, p,
    texte,
)

__all__ = ["generer", "montant"]


def _jour(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def generer(facture, logo: bytes | None) -> bytes:
    tampon = io.BytesIO()
    e = facture.emetteur
    franchise = bool(e.get("franchise_tva"))
    metier = profil(e.get("metier"))

    pied = " · ".join(x for x in [
        e.get("nom"), e.get("forme_juridique"),
        f"capital {e['capital']}" if e.get("capital") else "",
        f"SIRET {e['siret']}" if e.get("siret") else "",
        e.get("immatriculation"),
        f"TVA intracom. {e['tva_intracom']}" if e.get("tva_intracom") and not franchise else "",
    ] if x)

    def decor(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(DOUX)
        canvas.drawString(MARGE, 8 * mm, pied[:160])
        canvas.drawRightString(A4[0] - MARGE, 8 * mm, f"Facture {facture.numero} · page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        tampon, pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=14 * mm, bottomMargin=15 * mm,
        title=f"Facture {facture.numero}", author=e.get("nom") or "", subject=facture.titre, creator="Dicto",
    )
    elements: list = []

    # ---------- En-tête ----------
    bloc_emetteur: list = []
    if logo:
        image = Image(io.BytesIO(logo))
        ratio = min(45 * mm / image.imageWidth, 20 * mm / image.imageHeight)
        image.drawWidth, image.drawHeight = image.imageWidth * ratio, image.imageHeight * ratio
        image.hAlign = "LEFT"
        bloc_emetteur += [image, Spacer(1, 3 * mm)]
    coordonnees = [
        f"<font size=11><b>{texte(denomination(e.get('nom'), e.get('forme_juridique')))}</b></font>",
        texte(e.get("adresse")),
        texte(" ".join(x for x in [e.get("code_postal"), e.get("ville")] if x)),
        texte(e.get("telephone")),
        texte(e.get("email_contact")),
    ]
    bloc_emetteur.append(p("<br/>".join(c for c in coordonnees if c)))
    bloc_titre = [
        p("FACTURE", TITRE),
        p(f"<b>N° {texte(facture.numero)}</b>", DROITE),
        p(f"Date : {_jour(facture.date_emission)}", DROITE),
        p(f"{'Travaux réalisés' if metier.dechets else 'Prestation réalisée'} le {_jour(facture.date_execution)}", DROITE),
    ]
    if facture.devis_numero:
        bloc_titre.append(p(f"Selon devis n° {texte(facture.devis_numero)}", DROITE))
    entete = Table([[bloc_emetteur, bloc_titre]], colWidths=[LARGEUR * 0.55, LARGEUR * 0.45])
    entete.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    elements += [entete, Spacer(1, 5 * mm)]

    # ---------- Client ----------
    client = [p("<b>Client</b>", PETIT), p(f"<b>{texte(facture.client_nom)}</b>")]
    if facture.client_siren:
        client.append(p(f"SIREN / SIRET : {texte(facture.client_siren)}"))
    if facture.client_email:
        client.append(p(texte(facture.client_email)))
    # La facture doit porter l'adresse du client ; dans le bâtiment, c'est en général aussi celle du chantier
    lieu = "Adresse du client et du chantier" if metier.dechets else "Adresse du client"
    chantier = [p(f"<b>{lieu}</b>", PETIT), p(texte(facture.client_adresse) or "—")]
    bloc_client = Table([[client, chantier]], colWidths=[LARGEUR / 2, LARGEUR / 2])
    bloc_client.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, BORDURE), ("LINEAFTER", (0, 0), (0, 0), 0.6, BORDURE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements += [bloc_client, Spacer(1, 4 * mm)]
    elements.append(p(f"<b>Objet :</b> {texte(facture.titre)}"))
    elements.append(p("<b>Nature de l'opération :</b> prestation de services"))
    elements.append(Spacer(1, 3 * mm))

    # ---------- Lignes ----------
    lignes = [[p("<b>Désignation</b>"), p("<b>Qté</b>", DROITE), p("<b>Unité</b>"), p("<b>Prix unit. HT</b>", DROITE), p("<b>Total HT</b>", DROITE)]]
    for l in facture.lignes:
        lignes.append([
            p(texte(l["libelle"])), p(nombre(l["quantite"]), DROITE), p(texte(l["unite"])),
            p(montant(l["prix_unitaire_centimes"] / 100), DROITE), p(montant(l["total_centimes"] / 100), DROITE),
        ])
    tableau = Table(lignes, colWidths=[LARGEUR * 0.48, LARGEUR * 0.09, LARGEUR * 0.11, LARGEUR * 0.16, LARGEUR * 0.16], repeatRows=1)
    tableau.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FOND), ("LINEBELOW", (0, 0), (-1, 0), 0.8, ENCRE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, BORDURE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements += [tableau, Spacer(1, 3 * mm)]

    # ---------- Totaux ----------
    lignes_totaux = [[p("Total HT"), p(montant(facture.total_ht_centimes / 100), DROITE)]]
    if franchise:
        lignes_totaux.append([p("TVA"), p("non applicable", DROITE)])
    else:
        lignes_totaux.append([p(f"TVA {nombre(facture.taux_tva)} %"), p(montant(facture.total_tva_centimes / 100), DROITE)])
    lignes_totaux.append([p("<b>Total TTC à payer</b>"), p(f"<b>{montant(facture.total_ttc_centimes / 100)}</b>", DROITE)])
    bloc_totaux = Table(lignes_totaux, colWidths=[LARGEUR * 0.26, LARGEUR * 0.18], hAlign="RIGHT")
    bloc_totaux.setStyle(TableStyle([
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, ENCRE), ("BACKGROUND", (0, -1), (-1, -1), FOND),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    bloc = [bloc_totaux]
    if franchise:
        bloc += [Spacer(1, 1.5 * mm), p("TVA non applicable, art. 293 B du CGI", DROITE)]
    if facture.statut == "payee" and facture.date_paiement:
        bloc += [Spacer(1, 1.5 * mm), p(f"<b>Payée le {_jour(facture.date_paiement)}</b>", DROITE)]
    elements += [KeepTogether(bloc), Spacer(1, 4 * mm)]

    # ---------- Paiement et mentions ----------
    texte_assurance = assurance(
        metier, e.get("assurance_nom"), e.get("assurance_coordonnees"), e.get("assurance_contrat"), e.get("assurance_zone")
    )
    elements += [
        p("Paiement", SECTION),
        p(f"<b>Date d'échéance :</b> {_jour(facture.date_echeance)}"),
        p("Pas d'escompte pour paiement anticipé."),
        p("En cas de retard de paiement, des pénalités sont dues au taux d'intérêt appliqué par la Banque centrale "
          "européenne à son opération de refinancement la plus récente, majoré de 10 points.", PETIT),
        p("Client professionnel : indemnité forfaitaire pour frais de recouvrement de 40 € en cas de retard "
          "(articles L. 441-10 et D. 441-5 du Code de commerce).", PETIT),
    ]
    if texte_assurance:
        elements += [Spacer(1, 2 * mm), p(texte_assurance, PETIT)]

    doc.build(elements, onFirstPage=decor, onLaterPages=decor)
    return tampon.getvalue()
