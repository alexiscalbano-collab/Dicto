"""Relances automatiques par e-mail, pour les entreprises qui les ont activées (Mon entreprise).

- Facture ou facture d'acompte non payée : 1re relance le lendemain de l'échéance, puis tous les 7 jours,
  3 relances au plus, avec le PDF. Pas de relance pour une facture payée ou annulée par un avoir.
- Devis envoyé resté sans réponse 7 jours : une relance, avec un nouveau lien d'acceptation en ligne.
- Le client répond directement à l'entreprise (Reply-To).

Chaque relance est d'abord « réservée » en base (mise à jour conditionnelle) puis envoyée : deux processus
qui tournent en même temps n'envoient jamais la même relance deux fois. Si l'envoi échoue, la réservation est
annulée et la relance repartira au tour suivant. En plus, sur PostgreSQL, un verrou (pg_try_advisory_lock) fait
qu'un seul processus fait le passage : avec plusieurs workers ou serveurs, les autres le sautent.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.models import Devis, Entreprise, Facture
from app.services import email

log = logging.getLogger("dicto.relances")

MAX_RELANCES_FACTURE = 3
ECART = timedelta(days=7)
INTERVALLE_SECONDES = 60 * 60  # un passage par heure


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _repondre_a(e: Entreprise) -> str | None:
    return e.email_contact or next((u.email for u in e.utilisateurs if u.role == "patron"), None)


def _euros(centimes: int) -> str:
    from app.services.pdf_facture import montant

    return montant(centimes / 100).replace("\u00a0", " ").replace("\u202f", " ")


# ---------- Factures ----------

def facture_a_relancer(db: Session, f: Facture, maintenant: datetime) -> bool:
    from app.services.factures import a_payer, avoir_de

    return (
        f.type in ("facture", "acompte") and f.statut != "payee"
        and f.date_echeance < maintenant.date()
        and (f.relances or 0) < MAX_RELANCES_FACTURE
        and (f.relance_le is None or _utc(f.relance_le) <= maintenant - ECART)
        and bool(f.envoye_a or f.client_email) and a_payer(f) > 0
        and avoir_de(db, f) is None
    )


def texte_relance_facture(f: Facture, rang: int) -> tuple[str, str]:
    from app.services.factures import a_payer

    nom = " ".join(f.entreprise.nom.split())
    quoi = "facture d'acompte" if f.type == "acompte" else "facture"
    sujet = f"{'Dernier rappel' if rang >= MAX_RELANCES_FACTURE else 'Rappel'} : {quoi} {f.numero} – {nom}"
    texte = (
        f"Bonjour,\n\nSauf erreur de notre part, la {quoi} {f.numero} ({f.titre}) d'un montant de "
        f"{_euros(a_payer(f))} TTC, à régler avant le {f.date_echeance.strftime('%d/%m/%Y')}, n'a pas encore été payée.\n\n"
        "Si le paiement est déjà parti, merci de ne pas tenir compte de ce message. Sinon, vous trouverez la facture "
        "en pièce jointe.\n"
    )
    if rang >= MAX_RELANCES_FACTURE:
        texte += ("\nSans règlement de votre part, des pénalités de retard pourront s'appliquer, comme indiqué "
                  "sur la facture.\n")
    texte += f"\nPour toute question, il suffit de répondre à cet e-mail.\n\nCordialement,\n{nom}"
    return sujet, texte


def relancer_facture(db: Session, f: Facture, maintenant: datetime) -> bool:
    """Envoie la relance suivante. Renvoie False si une autre relance vient d'être faite ou si l'envoi échoue."""
    from app.services.factures import nom_fichier, pdf_de_facture

    rang = (f.relances or 0) + 1
    avant = f.relance_le
    pris = db.execute(
        update(Facture).where(Facture.id == f.id, Facture.relances == rang - 1)
        .values(relances=rang, relance_le=maintenant).execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    if not pris:
        return False
    db.refresh(f)
    sujet, texte = texte_relance_facture(f, rang)
    try:
        email.envoyer(f.envoye_a or f.client_email, sujet, texte,
                      pieces_jointes=[(nom_fichier(f), pdf_de_facture(f, db), "application/pdf")], repondre_a=_repondre_a(f.entreprise))
    except Exception:
        f.relances, f.relance_le = rang - 1, avant
        db.commit()
        raise
    return True


# ---------- Devis ----------

def devis_a_relancer(d: Devis, maintenant: datetime) -> bool:
    if d.statut != "envoye" or d.signe_le or d.refuse_le or d.relance_le or not d.envoye_a or not d.envoye_le:
        return False
    if _utc(d.envoye_le) > maintenant - ECART:
        return False
    # Encore valable ? (le lien suit la validité ; sans lien, on compte depuis l'envoi)
    from app.services.entreprise import valeur

    fin = _utc(d.lien_expire_le) if d.lien_expire_le else _utc(d.envoye_le) + timedelta(days=int(valeur(d.entreprise, "validite_jours") or 30))
    return fin > maintenant + timedelta(days=1)


def relancer_devis(db: Session, d: Devis, maintenant: datetime) -> bool:
    from app.services.acceptation import creer_lien
    from app.services.entreprise import valeur

    pris = db.execute(
        update(Devis).where(Devis.id == d.id, Devis.relance_le.is_(None))
        .values(relance_le=maintenant).execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    if not pris:
        return False
    db.refresh(d)
    fin = d.lien_expire_le
    if fin is None:
        fin = _utc(d.envoye_le) + timedelta(days=int(valeur(d.entreprise, "validite_jours") or 30))
    lien = creer_lien(d)
    d.lien_expire_le = fin  # la relance ne prolonge pas la validité du devis
    nom = " ".join(d.entreprise.nom.split())
    texte = (
        f"Bonjour,\n\nNous vous avons envoyé le {_utc(d.envoye_le).strftime('%d/%m/%Y')} notre devis {d.numero} "
        f"pour : {d.titre}. Avez-vous pu le consulter ?\n\n"
        f"Vous pouvez le relire et l'accepter en ligne ici (valable jusqu'au {_utc(fin).strftime('%d/%m/%Y')}) :\n{lien.url}\n\n"
        f"Pour toute question ou modification, il suffit de répondre à cet e-mail.\n\nCordialement,\n{nom}"
    )
    try:
        email.envoyer(d.envoye_a, f"Votre devis {d.numero} – {nom}", texte, repondre_a=_repondre_a(d.entreprise))
    except Exception:
        db.rollback()  # le nouveau lien n'est pas gardé : l'ancien reste valable
        db.execute(update(Devis).where(Devis.id == d.id).values(relance_le=None))
        db.commit()
        raise
    db.commit()
    return True


# ---------- Passage ----------

def faire_les_relances(db: Session, maintenant: datetime | None = None) -> dict[str, int]:
    """Un passage : relance tout ce qui doit l'être. Renvoie le nombre d'e-mails partis."""
    maintenant = maintenant or datetime.now(timezone.utc)
    faits = {"factures": 0, "devis": 0, "echecs": 0}
    actives = select(Entreprise.id).where(Entreprise.relances_auto.is_(True))

    factures = db.scalars(
        select(Facture).where(
            Facture.entreprise_id.in_(actives), Facture.type.in_(("facture", "acompte")), Facture.statut != "payee",
            Facture.date_echeance < maintenant.date(), Facture.relances < MAX_RELANCES_FACTURE,
        )
    ).all()
    for f in factures:
        if not facture_a_relancer(db, f, maintenant):
            continue
        try:
            faits["factures"] += relancer_facture(db, f, maintenant)
        except Exception:
            faits["echecs"] += 1
            log.exception("Relance de la facture %s impossible", f.id)

    devis = db.scalars(
        select(Devis).where(Devis.entreprise_id.in_(actives), Devis.statut == "envoye", Devis.relance_le.is_(None),
                            Devis.envoye_le <= maintenant - ECART)
    ).all()
    for d in devis:
        if not devis_a_relancer(d, maintenant):
            continue
        try:
            faits["devis"] += relancer_devis(db, d, maintenant)
        except Exception:
            faits["echecs"] += 1
            log.exception("Relance du devis %s impossible", d.id)
    return faits


VERROU_RELANCES = 4_815_162  # identifiant du verrou PostgreSQL réservé aux relances


def passage_unique(db: Session, maintenant: datetime | None = None) -> dict[str, int] | None:
    """Un passage, si aucun autre processus n'en fait un en ce moment (sinon None).

    Le verrou est tenu par une connexion à part, gardée ouverte pendant tout le passage : la session, elle,
    rend sa connexion à chaque commit."""
    moteur = db.get_bind()
    if moteur.dialect.name != "postgresql":
        return faire_les_relances(db, maintenant)
    with moteur.connect() as verrou:
        if not verrou.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": VERROU_RELANCES}):
            return None
        try:
            return faire_les_relances(db, maintenant)
        finally:
            verrou.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": VERROU_RELANCES})
            verrou.commit()


async def boucle(fabrique_session) -> None:
    """Tâche de fond lancée au démarrage de l'API : un passage par heure (le premier après une minute)."""
    await asyncio.sleep(60)
    while True:
        def passage():
            with fabrique_session() as db:
                return passage_unique(db)

        try:
            faits = await asyncio.to_thread(passage)
            if faits and any(faits.values()):
                log.info("Relances : %s", faits)
        except Exception:
            log.exception("Passage des relances impossible")
        await asyncio.sleep(INTERVALLE_SECONDES)
