"""Envoi d'e-mails.

- SMTP configuré (SMTP_HOST dans .env) : envoi réel.
- Pas de SMTP (dev) : le message s'affiche dans le terminal de l'API.
"""
import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger("dicto.email")


def envoyer(
    destinataire: str,
    sujet: str,
    texte: str,
    pieces_jointes: list[tuple[str, bytes, str]] | None = None,
    repondre_a: str | None = None,
) -> None:
    """pieces_jointes : [(nom du fichier, contenu, type MIME)]."""
    pieces_jointes = pieces_jointes or []
    if not settings.smtp_host:
        # Mode dev : jamais en production (voir README)
        entetes = [f"À : {destinataire}", f"Sujet : {sujet}"]
        if repondre_a:
            entetes.append(f"Répondre à : {repondre_a}")
        entetes += [f"Pièce jointe : {nom} ({len(contenu) // 1024 + 1} Ko)" for nom, contenu, _ in pieces_jointes]
        print("\n===== E-MAIL (mode dev, pas de SMTP) =====\n" + "\n".join(entetes) + f"\n\n{texte}\n"
              "==========================================\n", flush=True)
        return

    msg = EmailMessage()
    msg["From"] = settings.smtp_expediteur
    msg["To"] = destinataire
    msg["Subject"] = sujet
    if repondre_a:
        msg["Reply-To"] = repondre_a
    msg.set_content(texte)
    for nom, contenu, type_mime in pieces_jointes:
        principal, secondaire = type_mime.split("/", 1)
        msg.add_attachment(contenu, maintype=principal, subtype=secondaire, filename=nom)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.starttls()
        if settings.smtp_utilisateur:
            smtp.login(settings.smtp_utilisateur, settings.smtp_mot_de_passe)
        smtp.send_message(msg)


def envoyer_code(destinataire: str, code: str, but: str) -> None:
    raisons = {
        "activation": "activer la vérification par e-mail sur votre compte Dicto",
        "connexion": "vous connecter à Dicto",
        "action": "confirmer une modification de sécurité sur votre compte Dicto",
    }
    envoyer(
        destinataire,
        f"Votre code Dicto : {code}",
        f"Bonjour,\n\nVoici votre code pour {raisons.get(but, 'Dicto')} :\n\n    {code}\n\n"
        "Il est valable 10 minutes. Si vous n'êtes pas à l'origine de cette demande, ignorez ce message "
        "et changez votre mot de passe.\n\nL'équipe Dicto",
    )
