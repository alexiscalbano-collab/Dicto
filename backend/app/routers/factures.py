"""Factures : émises à partir d'un devis prêt, puis figées.

Une facture émise ne se modifie ni ne se supprime (numérotation continue, conservation 10 ans) :
tout ce qu'elle affiche est copié au moment de l'émission. Seuls changent ensuite le paiement et l'envoi.

- Acompte : un pourcentage du devis, ventilé par taux de TVA ; plusieurs possibles, 99 % au total au plus.
- Facture : toutes les lignes du devis, moins les acomptes déjà facturés → « reste à payer ».
- Avoir : annule entièrement une facture ou un acompte ; le devis peut ensuite être refacturé.
"""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Devis, Facture, Utilisateur
from app.security import utilisateur_courant, verifier_appartenance
from app.services import email, langues, pdf_facture, relances
from app.services.devis_enregistres import (
    envois,
)
from app.services.factures import (
    Acompte,
    DemandeAvoir,
    Emission,
    Envoi,
    FactureDetail,
    FactureResume,
    FacturesDuDevis,
    Paiement,
    a_payer,
    acomptes_valables,
    archiver_acquittee,
    avoir_de,
    charger,
    detail,
    devis_pret,
    facture_valable,
    figer,
    figer_acompte,
    inserer,
    nom_fichier,
    pdf_de_facture,
    resume,
)

router = APIRouter(prefix="/factures", tags=["Factures"])


@router.post("/depuis-devis/{devis_id:uuid}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def emettre(devis_id: uuid.UUID, data: Emission, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Émet la facture d'un devis (moins ses acomptes). Refusé si le devis n'est pas complet ou a déjà sa facture."""
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    if facture_valable(db, d):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a déjà sa facture.")
    d = devis_pret(db, devis_id, user, "la facture")
    aujourd_hui = date.today()
    if data.date_execution and data.date_execution > aujourd_hui:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La date de fin des travaux ne peut pas être dans le futur.")
    acomptes = acomptes_valables(db, d)
    champs = figer(d, data, aujourd_hui, acomptes)
    if acomptes and champs["reste_a_payer_centimes"] < 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Les acomptes dépassent le montant du devis : annulez-en un par un avoir.")
    if d.statut in ("brouillon", "envoye"):
        d.statut = "accepte"  # facturer un devis, c'est qu'il a été accepté
    return detail(inserer(db, user.entreprise_id, champs), db)


@router.post("/acompte/{devis_id:uuid}", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def acompte(devis_id: uuid.UUID, data: Acompte, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Facture d'acompte : un pourcentage du devis. Plusieurs possibles, 99 % au total au plus, avant la facture."""
    d = devis_pret(db, devis_id, user, "l'acompte")
    if facture_valable(db, d):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis est déjà facturé : plus d'acompte possible.")
    deja = sum(a.pourcentage or 0 for a in acomptes_valables(db, d))
    if deja + data.pourcentage >= 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Acomptes déjà facturés : {deja:g} %. Le total doit rester sous 100 %.")
    if d.statut in ("brouillon", "envoye"):
        d.statut = "accepte"
    return detail(inserer(db, user.entreprise_id, figer_acompte(d, round(data.pourcentage, 2), date.today())), db)


@router.post("/{facture_id:uuid}/avoir", response_model=FactureDetail, status_code=status.HTTP_201_CREATED)
def avoir(facture_id: uuid.UUID, data: DemandeAvoir, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Avoir d'annulation : reprend la facture (ou l'acompte) en négatif. La facture d'origine reste, marquée annulée."""
    f = charger(db, facture_id, user)
    if f.type == "avoir":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Un avoir ne s'annule pas.")
    if avoir_de(db, f):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette facture est déjà annulée.")
    if f.type == "acompte" and f.devis_id:
        solde = db.scalar(select(Facture).where(Facture.devis_id == f.devis_id, Facture.type == "facture"))
        if solde and avoir_de(db, solde) is None and any(a["numero"] == f.numero for a in (solde.acomptes_deduits or [])):
            raise HTTPException(status.HTTP_409_CONFLICT, f"Cet acompte est déduit de la facture {solde.numero} : annulez-la d'abord.")
    lignes = [{**l, "prix_unitaire_centimes": -l["prix_unitaire_centimes"], "total_centimes": -l["total_centimes"]} for l in f.lignes]
    aujourd_hui = date.today()
    champs = dict(
        devis_id=f.devis_id, devis_numero=f.devis_numero, type="avoir", facture_origine_id=f.id, motif=data.motif.strip(),
        statut="emise", date_emission=aujourd_hui, date_execution=f.date_execution, date_echeance=aujourd_hui,
        titre=f.titre, client_nom=f.client_nom, client_adresse=f.client_adresse, client_email=f.client_email,
        client_siren=f.client_siren, taux_tva=f.taux_tva, mention_exoneration=f.mention_exoneration,
        emetteur=f.emetteur, lignes=lignes, total_ht_centimes=-f.total_ht_centimes,
        total_tva_centimes=-f.total_tva_centimes, total_ttc_centimes=-f.total_ttc_centimes,
        langue=langues.valide(f.langue), traductions=f.traductions,
    )
    if champs["langue"] != "fr" and champs["motif"]:  # le motif de l'avoir, tapé maintenant : traduit s'il le peut
        traduites, _ = langues.completer(f.traductions, [*(f.traductions or {}), champs["motif"]], champs["langue"])
        champs["traductions"] = traduites or None
    return detail(inserer(db, user.entreprise_id, champs), db)


@router.get("", response_model=list[FactureResume])
def lister(user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    requete = select(Facture).where(Facture.entreprise_id == user.entreprise_id).order_by(Facture.numero.desc())
    return [resume(f, db) for f in db.scalars(requete)]


@router.get("/de-devis/{devis_id:uuid}", response_model=FacturesDuDevis)
def factures_du_devis(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    d = db.get(Devis, devis_id)
    verifier_appartenance(d, user)
    toutes = db.scalars(select(Facture).where(Facture.devis_id == d.id).order_by(Facture.numero)).all()
    deja = sum(a.pourcentage or 0 for a in acomptes_valables(db, d))
    libre = facture_valable(db, d) is None
    return FacturesDuDevis(
        factures=[resume(f, db) for f in toutes], facture_possible=libre,
        acompte_possible=libre and deja < 99, acomptes_pourcentage=deja,
    )


@router.get("/{facture_id:uuid}", response_model=FactureDetail)
def lire(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return detail(charger(db, facture_id, user), db)


@router.post("/{facture_id:uuid}/paiement", response_model=FactureDetail)
def paiement(facture_id: uuid.UUID, data: Paiement, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Marque la facture payée (date du jour par défaut) ou annule ce marquage."""
    f = charger(db, facture_id, user)
    if f.type == "avoir" or avoir_de(db, f):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Un avoir ou une facture annulée ne se paie pas.")
    if data.payee:
        jour = data.date_paiement or date.today()
        if jour > date.today() or jour < f.date_emission:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Date de paiement entre l'émission et aujourd'hui.")
        f.statut, f.date_paiement = "payee", jour
    else:
        f.statut, f.date_paiement = "emise", None
    db.commit()
    archiver_acquittee(f, db)
    return detail(f, db)


@router.get("/{facture_id:uuid}/pdf")
def pdf(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = charger(db, facture_id, user)
    return Response(
        pdf_de_facture(f, db), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nom_fichier(f)}"', "Cache-Control": "private, no-store"},
    )


@router.post("/{facture_id:uuid}/envoyer", response_model=FactureDetail)
def envoyer(facture_id: uuid.UUID, data: Envoi, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    f = charger(db, facture_id, user)
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)
    e = f.entreprise
    nom = " ".join(e.nom.split())
    quoi = {"avoir": "avoir", "acompte": "facture d'acompte"}.get(f.type, "facture")
    if f.type == "avoir":
        montant_texte = f"Montant : {pdf_facture.montant(-f.total_ttc_centimes / 100).replace(chr(160), ' ')} TTC en votre faveur."
    else:
        montant_texte = (f"Montant à régler : {pdf_facture.montant(a_payer(f) / 100).replace(chr(160), ' ')} TTC, "
                         f"avant le {f.date_echeance.strftime('%d/%m/%Y')}.")
    L = langues.Bilingue(f.langue)
    somme = pdf_facture.montant((-f.total_ttc_centimes if f.type == "avoir" else a_payer(f)) / 100).replace(chr(160), " ")
    corps = data.message.strip() or langues.email_bilingue(
        f.langue,
        f"Bonjour,\n\nVeuillez trouver ci-joint notre {quoi} {f.numero} pour : {f.titre}.\n"
        f"{montant_texte}\n\nCordialement,\n{nom}",
        "email_facture", quoi=langues.nom_commun(L.cle(f"{f.type}_court"), f.langue), n=f.numero,
        t=(f.traductions or {}).get(f.titre, f.titre), nom=nom,
        montant=L.cle("montant_avoir", m=somme) if f.type == "avoir"
        else L.cle("montant_a_payer", m=somme, d=f.date_echeance.strftime("%d/%m/%Y")),
    )
    piece = (nom_fichier(f), pdf_de_facture(f, db), "application/pdf")
    try:
        email.envoyer(str(data.email), f"{L.slash(quoi[0].upper() + quoi[1:], f.type + '_court')} {f.numero} – {nom}", corps, pieces_jointes=[piece],
                      repondre_a=e.email_contact or user.email)
    except email.EnvoiImpossible as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(err))
    if data.copie and user.email.lower() != str(data.email).lower():
        try:
            email.envoyer(user.email, f"[Copie] {quoi[0].upper()}{quoi[1:]} {f.numero} pour {data.email}", corps,
                          pieces_jointes=[piece])
        except email.EnvoiImpossible:
            pass
    envois.echec(cle)
    f.envoye_le, f.envoye_a = datetime.now(timezone.utc), str(data.email)
    db.commit()
    return detail(f, db)


@router.post("/{facture_id:uuid}/relancer", response_model=FactureDetail)
def relancer(facture_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Relance de paiement tout de suite (même texte que la relance automatique, PDF joint)."""
    f = charger(db, facture_id, user)
    if f.type == "avoir" or f.statut == "payee" or avoir_de(db, f) is not None or a_payer(f) <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Rien à relancer : la facture est payée ou annulée.")
    if not (f.envoye_a or f.client_email):
        raise HTTPException(status.HTTP_409_CONFLICT, "Envoyez d'abord la facture au client par e-mail.")
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)
    try:
        if not relances.relancer_facture(db, f, datetime.now(timezone.utc)):
            raise HTTPException(status.HTTP_409_CONFLICT, "Une relance vient d'être envoyée.")
    except email.EnvoiImpossible as err:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(err))
    envois.echec(cle)
    return detail(f, db)

