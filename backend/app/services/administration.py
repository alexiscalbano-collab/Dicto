"""Administration de Dicto : formule offerte à vie aux administrateurs (adresse dans ADMIN_EMAILS et confirmée).
Appelé au démarrage de l'API et à la confirmation de l'adresse d'un administrateur.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import security
from app.formules import FORMULES, LA_PLUS_COMPLETE
from app.models import JournalAdmin, Utilisateur


def offrir_aux_admins(db: Session) -> None:
    """Au démarrage : l'entreprise de chaque administrateur a la formule la plus complète (Entreprise,
    utilisateurs illimités), offerte à vie."""
    emails = security.emails_admin()
    if not emails:
        return
    for u in db.scalars(select(Utilisateur).where(func.lower(Utilisateur.email).in_(emails),
                                                  Utilisateur.email_verifie_le.is_not(None))).all():
        e = u.entreprise
        if e.formule != LA_PLUS_COMPLETE or not e.formule_offerte or e.suspendue_le:
            e.formule, e.formule_offerte, e.suspendue_le, e.suspension_motif = LA_PLUS_COMPLETE, True, None, None
            db.add(JournalAdmin(admin_email=u.email, action="formule", entreprise_id=e.id,
                                detail=f"Accès administrateur : {FORMULES[LA_PLUS_COMPLETE].nom} offerte à vie"))
    db.commit()
