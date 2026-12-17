"""Alerte par e-mail quand l'API plante (erreur 500), pour être prévenu avant le client.

- Adresse : ALERTE_EMAIL dans le .env (vide = pas d'alerte, l'erreur reste dans les journaux).
- Au plus une alerte toutes les 10 minutes pour la même erreur au même endroit.
- Le message ne contient aucune donnée de l'utilisateur : ni corps de la requête, ni identifiants,
  ni message de l'exception (il peut citer des valeurs). Seulement la route, le type d'erreur et
  l'endroit du code où elle s'est produite.
"""
import logging
import time
import traceback
from datetime import datetime, timezone

from app.config import settings
from app.services import email as email_service

log = logging.getLogger("dicto.alertes")

DELAI_ENTRE_ALERTES_S = 600
_dernieres: dict[str, float] = {}


def _lieu(exc: BaseException) -> str:
    """Dernière ligne du code de Dicto dans la pile d'appels (fichier:ligne, fonction)."""
    lieux = [f for f in traceback.extract_tb(exc.__traceback__) if "/app/" in f.filename.replace("\\", "/")]
    f = (lieux or traceback.extract_tb(exc.__traceback__) or [None])[-1]
    if f is None:
        return "inconnu"
    chemin = f.filename.replace("\\", "/")
    return f"{chemin[chemin.rfind('/app/') + 1:] if '/app/' in chemin else chemin}:{f.lineno} ({f.name})"


def signaler(methode: str, route: str, exc: BaseException) -> bool:
    """Envoie l'alerte si besoin. Renvoie True si un e-mail est parti."""
    lieu = _lieu(exc)
    log.error("Erreur 500 sur %s %s : %s à %s", methode, route, type(exc).__name__, lieu)
    if not settings.alerte_email:
        return False
    cle = f"{type(exc).__name__}|{route}|{lieu}"
    maintenant = time.monotonic()
    if maintenant - _dernieres.get(cle, -DELAI_ENTRE_ALERTES_S) < DELAI_ENTRE_ALERTES_S:
        return False
    _dernieres[cle] = maintenant
    heure = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    try:
        email_service.envoyer(
            settings.alerte_email,
            f"[Dicto] Erreur sur {methode} {route}",
            f"Une erreur 500 s'est produite sur le serveur Dicto.\n\n"
            f"Quand : {heure}\nRoute : {methode} {route}\nErreur : {type(exc).__name__}\nOù : {lieu}\n\n"
            "Détails dans les journaux du serveur :\n"
            "  docker compose -f docker-compose.prod.yml logs --since 1h backend\n\n"
            "Prochaine alerte pour la même erreur dans 10 minutes au plus tôt.",
        )
    except email_service.EnvoiImpossible:
        log.error("Alerte non envoyée : serveur d'e-mails indisponible")
        return False
    return True
