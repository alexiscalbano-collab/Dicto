/** Ce qui change à l'écran selon le métier (l'API a l'équivalent dans backend/app/metiers.py). */
export type Metier = "batiment" | "comptabilite" | "juridique" | "autre";

export type ProfilMetier = {
  libelle: string;
  quoi: string; // « le chantier », « la mission »…
  lieu: string; // « Adresse du chantier » ou « Adresse du client »
  lieuExemple: string;
  delai: string;
  delaiExemple: string;
  finPrestation: string; // date demandée à la facture
  dicteeExemple: string;
  assurance: string;
  assuranceAide: string;
  tvaDefaut: number;
  batiment: boolean; // assurance décennale avec zone, gestion des déchets, TVA réduite des travaux
  conditionsPaiement: string; // proposées par défaut (comme l'API)
};

export const METIERS: Record<Metier, ProfilMetier> = {
  batiment: {
    libelle: "Bâtiment et artisanat",
    quoi: "le chantier",
    lieu: "Adresse du chantier",
    lieuExemple: "Ex. : 12 rue des Lilas, 31130 Balma",
    delai: "Date de début et durée des travaux",
    delaiExemple: "Ex. : début en mars, 3 jours de travaux",
    finPrestation: "Date de fin des travaux",
    dicteeExemple:
      "Ex. : Salle de bain chez M. Martin à Balma. Dépose de la baignoire, douche à l'italienne avec receveur 120 par 90, paroi vitrée, faïence 6 m²…",
    assurance: "Assurance décennale",
    assuranceAide: "Obligatoire sur les devis et factures du bâtiment : l'assureur et la zone couverte.",
    tvaDefaut: 10,
    conditionsPaiement: "Acompte de 30 % à la signature, solde à la fin des travaux. Paiement par virement ou chèque.",
    batiment: true,
  },
  comptabilite: {
    libelle: "Expertise comptable, gestion, paie",
    quoi: "la mission",
    lieu: "Adresse du client",
    lieuExemple: "Ex. : 4 allée Jean Jaurès, 31000 Toulouse",
    delai: "Date de début et durée de la mission",
    delaiExemple: "Ex. : exercice 2027, de janvier à décembre",
    finPrestation: "Date de fin de la mission",
    dicteeExemple: "Ex. : Pour la SARL Dupont : tenue comptable sur 12 mois, bilan et liasse fiscale, bulletins de paie de 3 salariés…",
    assurance: "Assurance professionnelle",
    assuranceAide: "Responsabilité civile professionnelle. Si votre profession l'impose (expert-comptable…), indiquez-la : elle sera imprimée.",
    tvaDefaut: 20,
    conditionsPaiement: "Honoraires payables chaque mois par prélèvement ou virement, à réception de la facture.",
    batiment: false,
  },
  juridique: {
    libelle: "Droit et conseil juridique",
    quoi: "la mission",
    lieu: "Adresse du client",
    lieuExemple: "Ex. : 4 allée Jean Jaurès, 31000 Toulouse",
    delai: "Date de début et durée de la mission",
    delaiExemple: "Ex. : à partir du 15 janvier, environ 3 semaines",
    finPrestation: "Date de fin de la mission",
    dicteeExemple: "Ex. : Pour M. Leroy : rédaction des statuts d'une SAS, formalités d'immatriculation et deux heures de consultation…",
    assurance: "Assurance professionnelle",
    assuranceAide: "Responsabilité civile professionnelle. Si votre profession l'impose (avocat…), indiquez-la : elle sera imprimée.",
    tvaDefaut: 20,
    conditionsPaiement: "Provision de 30 % à la signature, solde à réception de la facture. Paiement par virement.",
    batiment: false,
  },
  autre: {
    libelle: "Autre activité (services, conseil, commerce…)",
    quoi: "la prestation",
    lieu: "Adresse du client",
    lieuExemple: "Ex. : 4 allée Jean Jaurès, 31000 Toulouse",
    delai: "Date et durée de la prestation",
    delaiExemple: "Ex. : les 12 et 13 mars",
    finPrestation: "Date de fin de la prestation",
    dicteeExemple: "Ex. : Pour l'entreprise Bernard : deux jours de formation pour 8 personnes, avec le support de cours…",
    assurance: "Assurance professionnelle",
    assuranceAide: "Facultative pour la plupart des activités. Si vous en avez une, elle sera imprimée sur vos devis.",
    tvaDefaut: 20,
    conditionsPaiement: "Paiement à réception de la facture, par virement.",
    batiment: false,
  },
};

export const LISTE_METIERS = Object.entries(METIERS).map(([valeur, p]) => ({ valeur: valeur as Metier, libelle: p.libelle }));

export function metier(m: string | null | undefined): ProfilMetier {
  return METIERS[(m ?? "batiment") as Metier] ?? METIERS.batiment;
}
