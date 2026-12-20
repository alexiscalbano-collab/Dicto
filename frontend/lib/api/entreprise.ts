import type { Metier } from "@/lib/metiers";
import { API, api } from "./client";

// Mon entreprise

export type ProfilEntreprise = {
  nom: string;
  metier_precision: string; // pour « Autre activité » : « paysagiste »
  forme_juridique: string;
  capital: string;
  adresse: string;
  code_postal: string;
  ville: string;
  telephone: string;
  email_contact: string | null;
  siret: string;
  immatriculation: string;
  tva_intracom: string;
  franchise_tva: boolean;
  assurance_nom: string;
  assurance_coordonnees: string;
  assurance_contrat: string;
  assurance_zone: string;
  mediateur_nom: string;
  mediateur_site: string;
  validite_jours: number;
  delai_paiement_jours: number;
  metier: Metier;
  clients_particuliers: boolean;
  relances_auto: boolean;
  devis_gratuit: boolean;
  conditions_paiement: string;
  gestion_dechets: string;
};

export type ProfilSortie = ProfilEntreprise & { a_un_logo: boolean; manquants: string[]; modifiable: boolean };

export const entrepriseApi = {
  lire: () => api<ProfilSortie>("/entreprise"),
  modifier: (profil: ProfilEntreprise) => api<ProfilSortie>("/entreprise", { method: "PUT", json: profil }),
  choisirMetier: (metier: Metier, precision: string) =>
    api<ProfilSortie>("/entreprise/metier", { method: "PUT", json: { metier, precision } }),
  envoyerLogo: (fichier: File) => {
    const donnees = new FormData();
    donnees.append("fichier", fichier);
    return api<ProfilSortie>("/entreprise/logo", { method: "POST", multipart: donnees });
  },
  supprimerLogo: () => api<ProfilSortie>("/entreprise/logo", { method: "DELETE" }),
  urlLogo: () => `${API}/entreprise/logo`,
};
