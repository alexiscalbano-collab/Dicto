"""Les formules d'abonnement de Dicto. Prix hors taxes, en euros par mois.

Les limites sont celles de la grille commerciale : elles seront appliquées avec le paiement (Stripe),
sauf le quota de recherches de prix sur internet, appliqué dès maintenant parce que chaque recherche coûte.
`None` = illimité. Une formule offerte par l'administrateur ne se paie pas et n'expire pas.
"""
from dataclasses import dataclass
from typing import Literal

CodeFormule = Literal["decouverte", "solo", "pro", "equipe", "entreprise"]


@dataclass(frozen=True)
class Formule:
    nom: str
    prix_mensuel: float
    prix_annuel_par_mois: float
    devis_par_mois: int | None
    dictees_par_mois: int | None
    documents: int | None
    pages_ocr_par_mois: int
    utilisateurs: int | None
    acceptation_en_ligne: bool
    relances: bool
    recherches_prix_par_mois: int  # recherches de prix sur internet (environ 0,03 € chacune chez Mistral)


FORMULES: dict[str, Formule] = {
    "decouverte": Formule("Découverte", 0, 0, 3, 10, 10, 0, 1, False, False, 0),
    "solo": Formule("Solo", 15, 12, None, 60, 100, 30, 1, True, False, 50),
    "pro": Formule("Pro", 25, 20, None, 200, 500, 200, 2, True, True, 150),
    "equipe": Formule("Équipe", 45, 36, None, 600, None, 1000, 5, True, True, 300),
    "entreprise": Formule("Entreprise", 89, 71, None, 2000, None, 3000, None, True, True, 600),  # utilisateurs illimités
}
LA_PLUS_COMPLETE = "entreprise"  # offerte à vie aux administrateurs
