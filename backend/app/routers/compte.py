"""Droits RGPD : export et suppression des données."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import security
from app.db import get_db
from app.models import Utilisateur
from app.routers import factures, mes_devis
from app.services import stockage

router = APIRouter(prefix="/compte", tags=["Données personnelles"])

PHRASE_CONFIRMATION = "SUPPRIMER"


# Tout le profil « Mon entreprise » (mentions du devis), sans le chemin interne du logo
CHAMPS_ENTREPRISE = (
    "forme_juridique", "capital", "adresse", "code_postal", "ville", "telephone", "email_contact",
    "siret", "immatriculation", "tva_intracom", "franchise_tva", "assurance_nom", "assurance_coordonnees",
    "assurance_contrat", "assurance_zone", "mediateur_nom", "mediateur_site", "validite_jours",
    "devis_gratuit", "conditions_paiement", "gestion_dechets", "delai_paiement_jours", "metier", "clients_particuliers", "relances_auto",
)
DATES_DEVIS = ("created_at", "updated_at", "envoye_le")


def _date(d: datetime | None) -> str | None:
    """Toutes les dates en UTC explicite (SQLite rend les dates sans fuseau)."""
    if d is None:
        return None
    return (d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)).isoformat()


def _devis(d) -> dict:
    sortie = mes_devis.detail(d).model_dump(mode="json")
    for cle in DATES_DEVIS:
        sortie[cle] = _date(getattr(d, cle, None))
    return sortie


class Suppression(BaseModel):
    mot_de_passe: str
    confirmation: str  # doit valoir "SUPPRIMER"


@router.get("/export")
def exporter(user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Droit d'accès / portabilité : toutes les données du compte en JSON.

    Le patron exporte les données de toute l'entreprise, un employé seulement les siennes.
    Les documents sont listés (nom, catégorie, date) ; leurs fichiers se téléchargent depuis la page Documents.
    Les devis sont complets : client, lignes, totaux.
    """
    def infos(u: Utilisateur) -> dict:
        return {
            "email": u.email,
            "role": u.role,
            "double_authentification": u.totp_actif,
            "cree_le": _date(u.created_at),
            "appareils": [
                {"appareil": s.appareil, "ip": s.ip, "derniere_activite": _date(s.derniere_activite), "deconnecte": s.revoquee}
                for s in u.sessions
            ],
        }

    membres = user.entreprise.utilisateurs if user.role == "patron" else [user]
    documents = [
        d for d in user.entreprise.documents if user.role == "patron" or d.ajoute_par_id == user.id
    ]
    devis = [d for d in user.entreprise.devis if user.role == "patron" or d.auteur_id == user.id]
    factures_ = user.entreprise.factures if user.role == "patron" else []
    return {
        "exporte_le": datetime.now(timezone.utc).isoformat(),
        "entreprise": {
            "nom": user.entreprise.nom,
            "creee_le": _date(user.entreprise.created_at),
            **{c: getattr(user.entreprise, c) for c in CHAMPS_ENTREPRISE},
            "logo": bool(user.entreprise.logo),
        },
        "utilisateurs": [infos(u) for u in membres],
        "documents": [
            {"nom": d.nom, "categorie": d.categorie, "taille_octets": d.taille, "ajoute_le": _date(d.created_at)}
            for d in documents
        ],
        "devis": [_devis(d) for d in devis],
        "factures": [factures.detail(f, db).model_dump(mode="json") for f in factures_],
    }


@router.delete("")
def supprimer(data: Suppression, response: Response, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Droit à l'effacement.

    - Patron : supprime l'entreprise ENTIÈRE (comptes, appareils, documents et leurs fichiers).
    - Employé : supprime seulement son compte.
    Suppression définitive, pas de corbeille.
    """
    if data.confirmation != PHRASE_CONFIRMATION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f'Tapez "{PHRASE_CONFIRMATION}" pour confirmer')
    if user.mot_de_passe is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, security.SANS_MOT_DE_PASSE)
    if not security.verifier_mot_de_passe(data.mot_de_passe, user.mot_de_passe):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe incorrect")

    entreprise_a_effacer = None
    if user.role == "patron":
        entreprise_a_effacer = user.entreprise_id
        db.delete(user.entreprise)
        perimetre = "entreprise"
    else:
        db.delete(user)
        perimetre = "compte"
    db.commit()
    if entreprise_a_effacer:
        stockage.supprimer_entreprise(entreprise_a_effacer)
    security.effacer_cookie_session(response)
    return {"supprime": perimetre}
