import { api } from "./client";
import type { DevisEnregistre } from "./devis";

// Prix fournisseurs

export type ReglagesPrix = { fournisseurs: string[]; coef_marge: number };
export type EtatPrix = ReglagesPrix & {
  fournisseurs_detectes: string[];
  internet_disponible: boolean;
  quota_mensuel: number;
  recherches_utilisees: number;
  recherches_restantes: number;
};
export type OffrePrix = {
  fournisseur: string;
  designation: string;
  prix_ht: number | null;
  prix_ttc: number | null;
  prix_reference_ht: number; // prix d'achat HT, pour comparer
  promo: boolean;
  prix_avant_promo: number | null;
  fin_promo: string | null;
  origine: "document" | "internet";
  source: string | null;
  document_id: string | null;
  url: string | null;
  releve_le: string | null;
};
export type LignePrix = {
  ligne_id: string;
  libelle: string;
  quantite: number;
  unite: string;
  prix_actuel: number;
  offres: OffrePrix[];
};
export type ComparaisonPrix = {
  lignes: LignePrix[];
  internet: { demande: boolean; fait: boolean; message: string | null; restantes: number };
  coef_marge: number;
};

export const prixApi = {
  etat: () => api<EtatPrix>("/prix-fournisseurs"),
  regler: (r: ReglagesPrix) => api<EtatPrix>("/prix-fournisseurs", { method: "PUT", json: r }),
  comparer: (devisId: string, internet: boolean) =>
    api<ComparaisonPrix>(`/devis/${devisId}/prix-fournisseurs`, { method: "POST", json: { internet } }),
  reprendre: (devisId: string, ligneId: string, o: OffrePrix) =>
    api<DevisEnregistre>(`/devis/${devisId}/lignes/${ligneId}/prix-fournisseur`, {
      method: "POST",
      json: {
        prix_achat_ht: o.prix_reference_ht,
        fournisseur: o.fournisseur,
        designation: o.designation,
        fin_promo: o.promo ? o.fin_promo : null,
        url: o.url,
      },
    }),
};
