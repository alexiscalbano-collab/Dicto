"""Profil de l'entreprise : valeurs par défaut, champs obligatoires selon le métier, contrôle du SIRET.
Les routes (Mon entreprise, logo, choix du métier) sont dans app/routers/entreprise.py.
"""
import re
from datetime import date

from app.metiers import profil
from app.models import Entreprise

# Valeurs proposées tant que rien n'a été saisi
PAR_DEFAUT = {
    "assurance_zone": "France métropolitaine",
    "validite_jours": 30,
    "delai_paiement_jours": 30,
    "metier": "batiment",
    "clients_particuliers": True,
    "relances_auto": False,
    "devis_gratuit": True,
    "franchise_tva": False,
    "gestion_dechets": "Les déchets du chantier sont triés et évacués par nos soins vers une déchetterie professionnelle agréée ; leur coût est compris dans le prix.",
}


# Ce qui doit être rempli pour sortir un devis conforme (le reste dépend du métier : voir obligatoires())
OBLIGATOIRES = {
    "nom": "nom de l'entreprise",
    "forme_juridique": "forme juridique",
    "adresse": "adresse",
    "code_postal": "code postal",
    "ville": "ville",
    "siret": "SIRET",
}


# Franchise en base de TVA : le texte de loi cité change le 1er janvier 2027 (recodification de la TVA dans le
# CIBS, reportée et renumérotée par l'ordonnance n° 2026-671 du 27 juillet 2026 : art. L. 233-3, pas L. 223-3).
# L'ancienne mention reste admise jusqu'au 30 juin 2028 : la date du document décide.
CIBS_EN_VIGUEUR = date(2027, 1, 1)


def mention_franchise(jour: date) -> str:
    if jour >= CIBS_EN_VIGUEUR:
        return "TVA non applicable, art. L. 233-3 du CIBS"
    return "TVA non applicable, art. 293 B du CGI"


def obligatoires(e: Entreprise) -> dict[str, str]:
    champs = dict(OBLIGATOIRES)
    p = profil(valeur(e, "metier"))
    if p.assurance_obligatoire:
        champs["assurance_nom"] = "assureur décennale" if p.zone_assurance else "assureur"
    if p.zone_assurance:
        champs["assurance_zone"] = "zone couverte par l'assurance"
    if valeur(e, "clients_particuliers"):
        champs["mediateur_nom"] = "médiateur de la consommation"
    return champs


def valeur(e: Entreprise, champ: str):
    v = getattr(e, champ)
    if v is None and champ == "conditions_paiement":
        return profil(e.metier).conditions_paiement  # dépend du métier
    return PAR_DEFAUT.get(champ) if v is None else v


def champs_manquants(e: Entreprise) -> list[str]:
    return [libelle for champ, libelle in obligatoires(e).items() if not str(valeur(e, champ) or "").strip()]


def siret_valide(siret: str) -> bool:
    """14 chiffres et clé de Luhn (La Poste a sa propre règle)."""
    if not re.fullmatch(r"\d{14}", siret):
        return False
    if siret.startswith("356000000"):
        return sum(int(c) for c in siret) % 5 == 0
    total = 0
    for i, c in enumerate(reversed(siret)):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0
