"""Ce qui change selon le métier : vocabulaire, consignes à l'IA, mentions des devis et factures.

Dicto sert à tout professionnel qui fait des devis. Le métier se choisit à l'inscription et dans
« Mon entreprise » ; une entreprise créée avant ce choix est rattachée au bâtiment.
"""
from dataclasses import dataclass, field
from typing import Literal

Metier = Literal["batiment", "comptabilite", "juridique", "autre"]
METIERS: tuple[str, ...] = ("batiment", "comptabilite", "juridique", "autre")
PAR_DEFAUT: Metier = "batiment"


@dataclass(frozen=True)
class Profil:
    libelle: str  # affiché dans « Mon entreprise »
    qui: str  # pour les consignes à l'IA : « un artisan du bâtiment »
    prestation: str  # « chantier », « mission »… (consignes à l'IA)
    lieu: str  # titre du cadre d'adresse sur le devis et la facture
    tva_defaut: float
    consigne_tva: str
    assurance: str  # nom de l'assurance professionnelle
    assurance_obligatoire: bool  # mention exigée sur les devis et factures
    zone_assurance: bool  # « couvrant les travaux réalisés en … » (bâtiment)
    dechets: bool  # mention de la gestion des déchets du chantier
    mention_accord: str  # mention manuscrite demandée au client
    exemple: str  # exemple complet donné à l'IA
    vocabulaire: str  # aide la transcription à écrire les mots du métier
    dictee_exemple: str  # affiché sur la page Dictée
    unites: tuple[str, ...] = field(default=("u", "forfait"))
    conditions_paiement: str = "Paiement à réception de la facture, par virement."


PROFILS: dict[str, Profil] = {
    "batiment": Profil(
        libelle="Bâtiment et artisanat",
        qui="un artisan du bâtiment",
        prestation="chantier",
        lieu="Adresse du chantier",
        tva_defaut=10.0,
        consigne_tva="10 pour des travaux dans un logement de plus de 2 ans, 5.5 pour une rénovation énergétique, 20 sinon",
        assurance="assurance de responsabilité civile décennale",
        assurance_obligatoire=True,
        zone_assurance=True,
        dechets=True,
        mention_accord="Devis reçu avant l'exécution des travaux",
        exemple=(
            "Extraits : [1] « REC-120 Receveur extra-plat 120x90 blanc u 389,00 € » ; [2] « Pose receveur | forfait | 150 » ; "
            "[3] ancien devis : « Kit étanchéité SPEC 1 u 145,00 € ».\n"
            "Dictée : « Douche chez Mme Roux, receveur 120 par 90. »\n"
            'Réponse : {"titre": "Douche – receveur extra-plat", "client": "Mme Roux", "adresse": "", "delai": "", '
            '"lignes": [{"libelle": "Receveur extra-plat 120x90 blanc (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389, "source": 1}, '
            '{"libelle": "Pose du receveur", "quantite": 1, "unite": "forfait", "prix_unitaire": 150, "source": 2}], '
            '"suggestions": [{"libelle": "Kit étanchéité SPEC", "raison": "présent dans un ancien devis de douche"}], "taux_tva": 10}'
        ),
        vocabulaire=(
            "Devis de travaux : salle de bain, douche à l'italienne, receveur extra-plat, paroi vitrée, faïence, "
            "carrelage, étanchéité, natte SPEC, chauffe-eau, ballon, mitigeur, WC suspendu, bâti, évacuation, "
            "PER, cuivre, PVC, dépose, pose, mètres carrés, m², forfait, TVA."
        ),
        dictee_exemple="Salle de bain chez M. Martin à Balma : dépose de la baignoire, douche à l'italienne avec receveur 120 par 90 et paroi vitrée. Début en mars.",
        unites=("u", "m²", "ml", "h", "forfait"),
        conditions_paiement="Acompte de 30 % à la signature, solde à la fin des travaux. Paiement par virement ou chèque.",
    ),
    "comptabilite": Profil(
        libelle="Expertise comptable, gestion, paie",
        qui="un cabinet d'expertise comptable",
        prestation="mission",
        lieu="Adresse du client",
        tva_defaut=20.0,
        consigne_tva="20, sauf si la dictée donne un autre taux",
        assurance="assurance de responsabilité civile professionnelle",
        assurance_obligatoire=False,
        zone_assurance=False,
        dechets=False,
        mention_accord="Bon pour accord",
        exemple=(
            "Extraits : [1] « Tenue comptable mensuelle | mois | 180 € HT » ; [2] « Bilan et liasse fiscale | forfait | 950 » ; "
            "[3] ancien devis : « Déclarations de TVA mensuelles 12 u 40,00 € ».\n"
            "Dictée : « SARL Dupont, tenue comptable sur l'année et le bilan. »\n"
            'Réponse : {"titre": "Mission comptable annuelle", "client": "SARL Dupont", "adresse": "", "delai": "", '
            '"lignes": [{"libelle": "Tenue comptable mensuelle", "quantite": 12, "unite": "mois", "prix_unitaire": 180, "source": 1}, '
            '{"libelle": "Bilan et liasse fiscale", "quantite": 1, "unite": "forfait", "prix_unitaire": 950, "source": 2}], '
            '"suggestions": [{"libelle": "Déclarations de TVA mensuelles", "raison": "présent dans un ancien devis de mission annuelle"}], "taux_tva": 20}'
        ),
        vocabulaire=(
            "Devis de mission comptable : tenue comptable, révision, bilan, liasse fiscale, comptes annuels, "
            "déclaration de TVA, bulletins de paie, DSN, prévisionnel, juridique annuel, approbation des comptes, "
            "lettre de mission, honoraires, forfait, mois, heure, HT, TVA."
        ),
        dictee_exemple="Pour la SARL Dupont : tenue comptable sur 12 mois, bilan et liasse fiscale, et les bulletins de paie de 3 salariés.",
        unites=("mois", "h", "forfait", "u"),
        conditions_paiement="Honoraires payables chaque mois par prélèvement ou virement, à réception de la facture.",
    ),
    "juridique": Profil(
        libelle="Droit et conseil juridique",
        qui="un cabinet juridique (avocat, juriste)",
        prestation="mission",
        lieu="Adresse du client",
        tva_defaut=20.0,
        consigne_tva="20, sauf si la dictée donne un autre taux",
        assurance="assurance de responsabilité civile professionnelle",
        assurance_obligatoire=False,
        zone_assurance=False,
        dechets=False,
        mention_accord="Bon pour accord",
        exemple=(
            "Extraits : [1] « Rédaction de statuts SAS | forfait | 1 200 € HT » ; [2] « Consultation | heure | 220 » ; "
            "[3] ancien devis : « Formalités d'immatriculation 1 u 250,00 € ».\n"
            "Dictée : « Création de société pour M. Leroy, statuts de SAS et deux heures de conseil. »\n"
            'Réponse : {"titre": "Création de SAS", "client": "M. Leroy", "adresse": "", "delai": "", '
            '"lignes": [{"libelle": "Rédaction des statuts de SAS", "quantite": 1, "unite": "forfait", "prix_unitaire": 1200, "source": 1}, '
            '{"libelle": "Consultation", "quantite": 2, "unite": "h", "prix_unitaire": 220, "source": 2}], '
            '"suggestions": [{"libelle": "Formalités d\'immatriculation", "raison": "présent dans un ancien devis de création"}], "taux_tva": 20}'
        ),
        vocabulaire=(
            "Devis de mission juridique : honoraires, consultation, rédaction d'actes, statuts, contrat, "
            "procédure, assignation, conclusions, audience, mise en demeure, formalités, greffe, "
            "convention d'honoraires, heure, forfait, HT, TVA."
        ),
        dictee_exemple="Pour M. Leroy : rédaction des statuts d'une SAS, formalités d'immatriculation et deux heures de consultation.",
        unites=("h", "forfait", "u"),
        conditions_paiement="Provision de 30 % à la signature, solde à réception de la facture. Paiement par virement.",
    ),
    "autre": Profil(
        libelle="Autre activité (services, conseil, commerce…)",
        qui="un professionnel indépendant",
        prestation="prestation",
        lieu="Adresse du client",
        tva_defaut=20.0,
        consigne_tva="20, sauf si la dictée donne un autre taux",
        assurance="assurance de responsabilité civile professionnelle",
        assurance_obligatoire=False,
        zone_assurance=False,
        dechets=False,
        mention_accord="Bon pour accord",
        exemple=(
            "Extraits : [1] « Journée de formation | jour | 900 € HT » ; [2] « Support de cours | u | 35 » ; "
            "[3] ancien devis : « Frais de déplacement 1 forfait 120,00 € ».\n"
            "Dictée : « Formation pour l'entreprise Bernard, deux jours, 8 participants avec support. »\n"
            'Réponse : {"titre": "Formation – 2 jours", "client": "Entreprise Bernard", "adresse": "", "delai": "", '
            '"lignes": [{"libelle": "Journée de formation", "quantite": 2, "unite": "jour", "prix_unitaire": 900, "source": 1}, '
            '{"libelle": "Support de cours", "quantite": 8, "unite": "u", "prix_unitaire": 35, "source": 2}], '
            '"suggestions": [{"libelle": "Frais de déplacement", "raison": "présent dans un ancien devis de formation"}], "taux_tva": 20}'
        ),
        vocabulaire="Devis de prestation : heure, jour, forfait, unité, déplacement, frais, acompte, HT, TVA.",
        dictee_exemple="Pour l'entreprise Bernard : deux jours de formation pour 8 personnes, avec le support de cours.",
        unites=("u", "h", "jour", "forfait"),
    ),
}


def profil(metier: str | None) -> Profil:
    return PROFILS.get(metier or PAR_DEFAUT, PROFILS[PAR_DEFAUT])
