"""Envoi d'e-mails.

- SMTP configuré (SMTP_HOST dans .env) : envoi réel.
- Pas de SMTP (dev) : le message s'affiche dans le terminal de l'API.
"""
import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger("dicto.email")


class EnvoiImpossible(Exception):
    """Le serveur d'e-mails a refusé ou n'a pas répondu (message lisible, sans détail technique sensible)."""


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
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_utilisateur:
                smtp.login(settings.smtp_utilisateur, settings.smtp_mot_de_passe)
            smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        log.error("SMTP : identifiants refusés")
        raise EnvoiImpossible("Le serveur d'e-mails refuse les identifiants (SMTP_UTILISATEUR / SMTP_MOT_DE_PASSE).")
    except smtplib.SMTPSenderRefused:
        log.error("SMTP : expéditeur refusé")
        raise EnvoiImpossible("Adresse d'expéditeur refusée : vérifiez-la chez votre fournisseur d'e-mails (SMTP_EXPEDITEUR).")
    except smtplib.SMTPRecipientsRefused:
        raise EnvoiImpossible("L'adresse du destinataire a été refusée.")
    except (smtplib.SMTPException, OSError) as e:
        log.error("SMTP : échec d'envoi (%s)", type(e).__name__)
        raise EnvoiImpossible("Le serveur d'e-mails ne répond pas. Réessayez dans un instant.")


def envoyer_invitation(destinataire: str, entreprise: str, invite_par: str, lien: str) -> None:
    envoyer(
        destinataire,
        f"{entreprise} vous invite sur Dicto",
        f"Bonjour,\n\n{invite_par} vous invite à rejoindre l'équipe de {entreprise} sur Dicto, "
        "pour préparer des devis à la voix avec les prix de l'entreprise.\n\n"
        f"Pour créer votre accès, ouvrez ce lien :\n\n{lien}\n\n"
        "Il est valable 7 jours. Si vous ne connaissez pas cette entreprise, ignorez ce message.\n\nL'équipe Dicto",
    )


def envoyer_compte_existant(destinataire: str, site: str) -> None:
    """Inscription avec une adresse déjà inscrite : l'écran n'en dit rien, mais le titulaire est guidé."""
    envoyer(
        destinataire,
        "Vous avez déjà un compte Dicto",
        "Bonjour,\n\nQuelqu'un vient de vouloir créer un compte Dicto avec votre adresse e-mail, "
        "qui a déjà un compte. Si c'est vous :\n\n"
        f"- pour vous connecter : {site}/connexion\n"
        f"- si vous avez oublié votre mot de passe : {site}/mot-de-passe-oublie\n\n"
        "Si ce n'est pas vous, ignorez ce message : votre compte n'a pas changé.\n\nL'équipe Dicto",
    )


def envoyer_lien_reinitialisation(destinataire: str, lien: str) -> None:
    envoyer(
        destinataire,
        "Réinitialiser votre mot de passe Dicto",
        "Bonjour,\n\nPour choisir un nouveau mot de passe, ouvrez ce lien :\n\n"
        f"{lien}\n\n"
        "Il est valable 30 minutes et ne sert qu'une fois. Si vous n'avez rien demandé, ignorez ce message : "
        "votre mot de passe actuel reste valable.\n\nL'équipe Dicto",
    )


def envoyer_code(destinataire: str, code: str, but: str) -> None:
    raisons = {
        "activation": "activer la vérification par e-mail sur votre compte Dicto",
        "inscription": "confirmer votre adresse e-mail et activer votre compte Dicto",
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
