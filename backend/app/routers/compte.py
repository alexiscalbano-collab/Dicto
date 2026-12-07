"""Droits RGPD : export et suppression des données."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import security
from app.db import get_db
from app.models import Utilisateur

router = APIRouter(prefix="/compte", tags=["Données personnelles"])

PHRASE_CONFIRMATION = "SUPPRIMER"


class Suppression(BaseModel):
    mot_de_passe: str
    confirmation: str  # doit valoir "SUPPRIMER"


@router.get("/export")
def exporter(user: Utilisateur = Depends(security.utilisateur_courant)):
    """Droit d'accès / portabilité : toutes les données du compte en JSON.

    Le patron exporte les données de toute l'entreprise, un employé seulement les siennes.
    TODO : ajouter documents et devis quand leurs tables existeront.
    """
    def infos(u: Utilisateur) -> dict:
        return {
            "email": u.email,
            "role": u.role,
            "double_authentification": u.totp_actif,
            "cree_le": u.created_at.isoformat(),
            "appareils": [
                {"appareil": s.appareil, "ip": s.ip, "derniere_activite": s.derniere_activite.isoformat(), "deconnecte": s.revoquee}
                for s in u.sessions
            ],
        }

    membres = user.entreprise.utilisateurs if user.role == "patron" else [user]
    return {
        "exporte_le": datetime.now(timezone.utc).isoformat(),
        "entreprise": {"nom": user.entreprise.nom, "creee_le": user.entreprise.created_at.isoformat()},
        "utilisateurs": [infos(u) for u in membres],
    }


@router.delete("")
def supprimer(data: Suppression, response: Response, user: Utilisateur = Depends(security.utilisateur_courant), db: Session = Depends(get_db)):
    """Droit à l'effacement.

    - Patron : supprime l'entreprise ENTIÈRE (comptes, appareils, et plus tard docs + devis).
    - Employé : supprime seulement son compte.
    Suppression définitive, pas de corbeille.
    """
    if data.confirmation != PHRASE_CONFIRMATION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f'Tapez "{PHRASE_CONFIRMATION}" pour confirmer')
    if not security.verifier_mot_de_passe(data.mot_de_passe, user.mot_de_passe):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe incorrect")

    if user.role == "patron":
        db.delete(user.entreprise)
        perimetre = "entreprise"
    else:
        db.delete(user)
        perimetre = "compte"
    db.commit()
    security.effacer_cookie_session(response)
    # TODO : supprimer aussi les fichiers uploadés sur le disque / stockage
    return {"supprime": perimetre}
