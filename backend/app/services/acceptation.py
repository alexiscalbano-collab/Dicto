"""Lien d'acceptation en ligne d'un devis : le client le reçoit par e-mail et accepte ou refuse sans compte.
Seule l'empreinte du lien est gardée en base. Les routes sont dans app/routers/acceptation.py.
"""
import secrets
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel

from app import security
from app.config import settings
from app.models import Devis
from app.services.entreprise import valeur


class LienAcceptation(BaseModel):
    url: str
    expire_le: datetime


def creer_lien(d: Devis) -> LienAcceptation:
    """Nouveau lien (l'ancien ne marche plus). À appeler avant db.commit()."""
    secret = secrets.token_urlsafe(32)
    d.lien_empreinte = security.empreinte("acceptation", d.id, secret)
    d.lien_expire_le = datetime.now(timezone.utc) + timedelta(days=int(valeur(d.entreprise, "validite_jours") or 30))
    return LienAcceptation(url=f"{settings.frontend_url}/accepter#jeton={d.id}.{secret}", expire_le=d.lien_expire_le)
