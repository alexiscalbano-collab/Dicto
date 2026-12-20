"""Devis enregistrés : création depuis le brouillon de l'IA, liste, fiche, modification, suppression.

Les totaux sont toujours recalculés par le serveur (services/devis_enregistres.py), jamais repris du navigateur.
Une ligne « à vérifier » ou « à compléter » n'entre pas dans le total tant que le professionnel ne l'a pas validée.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.metiers import profil
from app.models import Devis, Facture, Utilisateur
from app.security import utilisateur_courant
from app.services import email, pdf_devis
from app.services.acceptation import creer_lien
from app.services.devis_enregistres import (
    Creation,
    DevisDetail,
    DevisResume,
    Envoi,
    Modification,
    appliquer,
    charger,
    detail,
    envois,
    nom_fichier_pdf,
    pdf_du_devis,
    problemes,
    prochain_numero,
    resume,
    sans_ids,
    totaux,
)
from app.services.entreprise import valeur

router = APIRouter(prefix="/devis", tags=["Devis enregistrés"])


@router.get("", response_model=list[DevisResume])
def lister(limite: int = 50, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Devis de l'entreprise, du plus récemment modifié au plus ancien."""
    requete = (
        select(Devis).where(Devis.entreprise_id == user.entreprise_id)
        .order_by(Devis.updated_at.desc(), Devis.numero.desc()).limit(max(1, min(limite, 200)))
    )
    return [resume(d) for d in db.scalars(requete)]


@router.post("", response_model=DevisDetail, status_code=status.HTTP_201_CREATED)
def creer(data: Creation, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Enregistre un devis (en général le brouillon proposé par l'IA)."""
    for essai in range(3):  # deux créations simultanées peuvent viser le même numéro
        d = Devis(
            entreprise_id=user.entreprise_id, auteur_id=user.id,
            numero=prochain_numero(db, user.entreprise_id), dictee=data.dictee.strip(),
        )
        db.add(d)
        appliquer(d, data, db, user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(d)
        return detail(d)
    raise HTTPException(status.HTTP_409_CONFLICT, "Réessayez dans un instant.")


@router.get("/{devis_id:uuid}", response_model=DevisDetail)
def lire(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    return detail(charger(db, devis_id, user))


@router.put("/{devis_id:uuid}", response_model=DevisDetail)
def modifier(devis_id: uuid.UUID, data: Modification, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Remplace l'en-tête et toutes les lignes (le navigateur envoie le devis complet)."""
    d = charger(db, devis_id, user)
    if d.signe_le:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a été accepté en ligne par le client : il ne se modifie plus. "
                                                      "Faites un nouveau devis si besoin.")
    avant = detail(d).model_dump(include={"titre", "client", "adresse", "delai", "taux_tva", "lignes", "mention_exoneration"})
    appliquer(d, data, db, user)
    db.flush()
    apres = detail(d).model_dump(include={"titre", "client", "adresse", "delai", "taux_tva", "lignes", "mention_exoneration"})
    if sans_ids(avant) != sans_ids(apres):
        d.lien_empreinte = d.lien_expire_le = None  # le client ne doit pas accepter une version qu'il n'a pas reçue
    d.statut = data.statut
    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return detail(d)


@router.delete("/{devis_id:uuid}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer(devis_id: uuid.UUID, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    d = charger(db, devis_id, user)
    if db.scalar(select(Facture.id).where(Facture.devis_id == d.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce devis a été facturé : il est conservé avec sa facture.")
    db.delete(d)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{devis_id:uuid}/pdf")
def pdf(devis_id: uuid.UUID, apercu: bool = False, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """PDF du devis. Refusé tant qu'il manque une information obligatoire, sauf en aperçu (filigrane « APERÇU »)."""
    d = charger(db, devis_id, user)
    manque = problemes(d)
    if manque and not apercu:
        raise HTTPException(status.HTTP_409_CONFLICT, "À compléter avant le PDF : " + " ; ".join(manque))
    contenu = pdf_du_devis(d, apercu=manque if apercu else None)
    return Response(
        contenu, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nom_fichier_pdf(d)}"', "Cache-Control": "private, no-store"},
    )


@router.post("/{devis_id:uuid}/envoyer", response_model=DevisDetail)
def envoyer(devis_id: uuid.UUID, data: Envoi, user: Utilisateur = Depends(utilisateur_courant), db: Session = Depends(get_db)):
    """Envoie le PDF au client par e-mail ; les réponses du client arrivent chez le professionnel (Reply-To)."""
    d = charger(db, devis_id, user)
    manque = problemes(d)
    if manque:
        raise HTTPException(status.HTTP_409_CONFLICT, "À compléter avant l'envoi : " + " ; ".join(manque))
    cle = f"envoi:{user.entreprise_id}"
    envois.verifier(cle)

    e = d.entreprise
    repondre_a = e.email_contact or user.email
    nom = " ".join(e.nom.split())  # pas de retour à la ligne dans un en-tête d'e-mail
    lien = creer_lien(d) if d.statut != "accepte" and not d.signe_le else None  # déjà accepté : pas de lien
    en_ligne = f"Pour l'accepter en ligne, en un clic :\n{lien.url}\n\nOu renvoyez-le" if lien else "Pour l'accepter, renvoyez-le"
    corps = data.message.strip() or (
        f"Bonjour,\n\nVeuillez trouver ci-joint notre devis {d.numero} pour : {d.titre}.\n"
        f"Montant : {pdf_devis.montant(totaux(d).total_ttc).replace(chr(160), ' ')} TTC.\n\n"
        f"{en_ligne} signé avec la mention « {profil(valeur(e, 'metier')).mention_accord} ».\n\n"
        f"Cordialement,\n{nom}"
    )
    if lien and data.message.strip():
        corps += f"\n\nAccepter le devis en ligne : {lien.url}"
    piece = (nom_fichier_pdf(d), pdf_du_devis(d), "application/pdf")
    try:
        email.envoyer(str(data.email), f"Devis {d.numero} – {nom}", corps, pieces_jointes=[piece], repondre_a=repondre_a)
    except email.EnvoiImpossible as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))
    if data.copie and user.email.lower() != str(data.email).lower():
        try:
            email.envoyer(user.email, f"[Copie] Devis {d.numero} envoyé à {data.email}", corps, pieces_jointes=[piece])
        except email.EnvoiImpossible:
            pass  # le devis est parti chez le client : la copie manquée ne doit pas annuler l'envoi
    envois.echec(cle)  # compte l'envoi dans la limite horaire

    d.client_email = str(data.email)
    d.envoye_le = datetime.now(timezone.utc)
    d.envoye_a = str(data.email)
    if d.statut == "brouillon":
        d.statut = "envoye"
    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return detail(d)

