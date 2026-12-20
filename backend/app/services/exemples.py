"""Documents d'exemple chargés en un clic au démarrage, selon le métier.

Ce sont de petits fichiers texte et CSV réalistes mais fictifs : ils permettent d'essayer la dictée,
la recherche et l'assistant avant d'avoir ajouté ses vrais documents. Leur nom commence par PREFIXE,
ce qui permet de les retirer tous d'un coup.
"""
from dataclasses import dataclass

PREFIXE = "Exemple – "


@dataclass(frozen=True)
class Exemple:
    nom: str  # sans le préfixe
    categorie: str  # tarifs, fournisseur, ancien_devis, legal
    contenu: str


def _csv(lignes: list[tuple[str, str, str, str]]) -> str:
    return "Désignation;Unité;Prix HT (€);TVA\n" + "\n".join(";".join(l) for l in lignes) + "\n"


CGV_COMMUNES = """Conditions générales (exemple)

1. Validité : le devis est valable 30 jours à compter de sa date.
2. Acompte : 30 % à la commande, le solde à la fin de la prestation.
3. Paiement : à 30 jours date de facture, par virement.
4. Retard de paiement : pénalités au taux de la BCE majoré de 10 points, et indemnité forfaitaire de 40 € pour frais de recouvrement (clients professionnels).
5. Droit de rétractation : 14 jours pour un consommateur ayant signé hors établissement.
6. Médiation : en cas de litige, le client consommateur peut recourir gratuitement au médiateur de la consommation indiqué sur le devis.
"""

EXEMPLES: dict[str, list[Exemple]] = {
    "batiment": [
        Exemple("Tarifs plomberie et salle de bain.csv", "tarifs", _csv([
            ("Taux horaire main d'œuvre", "h", "52,00", "10 %"),
            ("Déplacement (zone 20 km)", "forfait", "35,00", "10 %"),
            ("Dépose baignoire et évacuation gravats", "forfait", "280,00", "10 %"),
            ("Receveur de douche extra-plat 120×90", "u", "389,00", "10 %"),
            ("Paroi de douche vitrée 120 cm", "u", "420,00", "10 %"),
            ("Faïence murale 30×60", "m²", "42,00", "10 %"),
            ("Pose de faïence", "m²", "55,00", "10 %"),
            ("Kit d'étanchéité sous carrelage", "u", "95,00", "10 %"),
            ("Mitigeur thermostatique de douche", "u", "185,00", "10 %"),
            ("WC suspendu avec bâti-support", "u", "540,00", "10 %"),
            ("Pose WC suspendu", "forfait", "320,00", "10 %"),
            ("Chauffe-eau électrique 200 L", "u", "690,00", "10 %"),
            ("Remplacement chauffe-eau (pose et raccordement)", "forfait", "260,00", "10 %"),
            ("Chaudière gaz à condensation", "u", "2 900,00", "5,5 %"),
            ("Tube multicouche Ø16", "m", "4,20", "10 %"),
        ])),
        Exemple("Ancien devis – douche à l'italienne.txt", "ancien_devis", """Devis n° 2026-012 (exemple)
Client : M. Durand, 8 rue des Lilas, 31000 Toulouse
Objet : remplacement d'une baignoire par une douche à l'italienne

Dépose baignoire et évacuation gravats — 1 forfait — 280,00 €
Receveur extra-plat 120×90 — 1 u × 389,00 € — 389,00 €
Paroi vitrée 120 cm — 1 u × 420,00 € — 420,00 €
Kit d'étanchéité — 1 u × 95,00 € — 95,00 €
Faïence murale 30×60 — 6 m² × 42,00 € — 252,00 €
Pose de faïence — 6 m² × 55,00 € — 330,00 €
Mitigeur thermostatique — 1 u × 185,00 € — 185,00 €
Déplacement — 1 forfait — 35,00 €

Total HT : 1 986,00 € — TVA 10 % : 198,60 € — Total TTC : 2 184,60 €
Délai : 5 jours de travaux.
"""),
        Exemple("Tarif fournisseur Sanitaire Sud.csv", "fournisseur",
                "Désignation;Réf.;Prix HT (€);Prix promo HT (€);Fin promo\n"
                "Receveur de douche extra-plat 120×90;REC-120;265,00;229,00;31/01\n"
                "Paroi de douche vitrée 120 cm;PAR-120;298,00\n"
                "Mitigeur thermostatique de douche;MIT-TH;142,00;119,00;31/01\n"
                "Kit d'étanchéité sous carrelage;KIT-ET;61,00\n"
                "WC suspendu avec bâti-support;WCS-01;389,00\n"
                "Chauffe-eau électrique 200 L;CE-200;455,00;419,00;15/01\n"),
        Exemple("Conditions générales.txt", "legal", CGV_COMMUNES + "7. Garanties : garantie de parfait achèvement (1 an), biennale (2 ans) et décennale.\n"),
    ],
    "comptabilite": [
        Exemple("Grille d'honoraires cabinet.csv", "tarifs", _csv([
            ("Tenue comptable mensuelle (TPE, moins de 50 pièces)", "mois", "120,00", "20 %"),
            ("Tenue comptable mensuelle (50 à 150 pièces)", "mois", "220,00", "20 %"),
            ("Bilan et comptes annuels", "forfait", "1 200,00", "20 %"),
            ("Liasse fiscale", "forfait", "450,00", "20 %"),
            ("Déclaration de TVA", "déclaration", "60,00", "20 %"),
            ("Bulletin de paie", "bulletin", "28,00", "20 %"),
            ("Création de société (statuts et formalités)", "forfait", "890,00", "20 %"),
            ("Prévisionnel financier", "forfait", "650,00", "20 %"),
            ("Rendez-vous conseil", "h", "110,00", "20 %"),
            ("Déclaration de revenus du dirigeant", "forfait", "180,00", "20 %"),
        ])),
        Exemple("Ancienne lettre de mission – SARL Boulangerie.txt", "ancien_devis", """Proposition d'honoraires n° 2026-031 (exemple)
Client : SARL Boulangerie du Centre, Toulouse
Objet : mission de tenue et de présentation des comptes annuels

Tenue comptable mensuelle (50 à 150 pièces) — 12 mois × 220,00 € — 2 640,00 €
Bilan et comptes annuels — 1 forfait — 1 200,00 €
Liasse fiscale — 1 forfait — 450,00 €
Déclarations de TVA — 12 × 60,00 € — 720,00 €
Bulletins de paie — 36 × 28,00 € — 1 008,00 €

Total HT : 6 018,00 € — TVA 20 % : 1 203,60 € — Total TTC : 7 221,60 €
Durée : exercice 2026.
"""),
        Exemple("Conditions générales de la mission.txt", "legal", CGV_COMMUNES.replace("30 % à la commande", "honoraires mensualisés")
                + "7. La mission est régie par la lettre de mission et les normes professionnelles de l'Ordre des experts-comptables.\n"),
    ],
    "juridique": [
        Exemple("Barème d'honoraires.csv", "tarifs", _csv([
            ("Consultation juridique", "h", "180,00", "20 %"),
            ("Rédaction de statuts de SAS", "forfait", "1 200,00", "20 %"),
            ("Contrat de travail (CDI)", "forfait", "450,00", "20 %"),
            ("Conditions générales de vente", "forfait", "900,00", "20 %"),
            ("Mise en demeure", "forfait", "250,00", "20 %"),
            ("Dépôt de marque (accompagnement, hors taxe INPI)", "forfait", "390,00", "20 %"),
            ("Bail commercial (rédaction)", "forfait", "1 500,00", "20 %"),
            ("Approbation des comptes annuels", "forfait", "350,00", "20 %"),
            ("Frais de déplacement", "forfait", "60,00", "20 %"),
        ])),
        Exemple("Ancienne convention d'honoraires – création SAS.txt", "ancien_devis", """Convention d'honoraires n° 2026-019 (exemple)
Client : M. Bernard, projet de société « Atelier B »
Objet : création d'une SAS et premiers contrats

Rédaction de statuts de SAS — 1 forfait — 1 200,00 €
Dépôt de marque (accompagnement) — 1 forfait — 390,00 €
Conditions générales de vente — 1 forfait — 900,00 €
Consultation juridique — 2 h × 180,00 € — 360,00 €

Total HT : 2 850,00 € — TVA 20 % : 570,00 € — Total TTC : 3 420,00 €
Frais de greffe et taxes INPI en sus, refacturés au réel.
"""),
        Exemple("Conditions d'intervention.txt", "legal", CGV_COMMUNES.replace("30 % à la commande", "provision de 30 % à la signature")
                + "7. Les honoraires sont fixés librement par convention ; les débours sont refacturés au réel.\n"),
    ],
    "autre": [
        Exemple("Grille de tarifs.csv", "tarifs", _csv([
            ("Heure de prestation", "h", "45,00", "20 %"),
            ("Demi-journée", "forfait", "170,00", "20 %"),
            ("Journée", "forfait", "320,00", "20 %"),
            ("Déplacement (zone 20 km)", "forfait", "30,00", "20 %"),
            ("Frais kilométriques au-delà", "km", "0,60", "20 %"),
            ("Matériel fourni", "forfait", "50,00", "20 %"),
            ("Compte rendu écrit", "forfait", "80,00", "20 %"),
        ])),
        Exemple("Ancien devis – prestation sur 2 jours.txt", "ancien_devis", """Devis n° 2026-007 (exemple)
Client : Association Les Amis du Quartier, Toulouse
Objet : animation d'un atelier sur deux journées

Journée — 2 × 320,00 € — 640,00 €
Matériel fourni — 1 forfait — 50,00 €
Déplacement — 2 × 30,00 € — 60,00 €
Compte rendu écrit — 1 forfait — 80,00 €

Total HT : 830,00 € — TVA 20 % : 166,00 € — Total TTC : 996,00 €
"""),
        Exemple("Conditions générales.txt", "legal", CGV_COMMUNES),
    ],
}


def pour(metier: str | None) -> list[Exemple]:
    return EXEMPLES.get(metier or "batiment", EXEMPLES["autre"])
