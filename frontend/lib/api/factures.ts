import { API, api } from "./client";
import type { DetailTva } from "./devis";

// Factures

export type StatutFacture = "emise" | "payee" | "en_retard" | "annulee" | "avoir";
export type TypeFacture = "facture" | "acompte" | "avoir";
export type ResumeFacture = {
  id: string;
  numero: string;
  type: TypeFacture;
  statut: StatutFacture;
  titre: string;
  client: string;
  total_ttc: number;
  a_payer: number;
  date_emission: string;
  date_echeance: string;
  date_paiement: string | null;
};
export type Facture = ResumeFacture & {
  devis_id: string | null;
  devis_numero: string;
  date_execution: string;
  adresse: string;
  client_email: string | null;
  client_siren: string | null;
  taux_tva: number;
  franchise_tva: boolean;
  mention_exoneration: string;
  lignes: { libelle: string; quantite: number; unite: string; prix_unitaire: number; total_ht: number; taux_tva: number }[];
  total_ht: number;
  total_tva: number;
  detail_tva: DetailTva[];
  envoye_le: string | null;
  envoye_a: string | null;
  relances: number;
  relance_le: string | null;
  pourcentage: number | null;
  motif: string | null;
  origine: { id: string; numero: string } | null;
  annulee_par: { id: string; numero: string } | null;
  acomptes_deduits: { numero: string; date: string; ttc: number }[];
  electronique: boolean; // PDF avec le XML Factur-X (facture électronique) ; sinon PDF simple
  langue: string; // fr = français seul ; sinon français + traduction (copiée du devis, figée)
};

export type FacturesDuDevis = {
  factures: ResumeFacture[];
  facture_possible: boolean;
  acompte_possible: boolean;
  acomptes_pourcentage: number;
};

export const facturesApi = {
  lister: () => api<ResumeFacture[]>("/factures"),
  lire: (id: string) => api<Facture>(`/factures/${id}`),
  duDevis: (devisId: string) => api<FacturesDuDevis>(`/factures/de-devis/${devisId}`),
  emettre: (devisId: string, donnees: { date_execution: string; client_siren: string }) =>
    api<Facture>(`/factures/depuis-devis/${devisId}`, { method: "POST", json: donnees }),
  acompte: (devisId: string, pourcentage: number) =>
    api<Facture>(`/factures/acompte/${devisId}`, { method: "POST", json: { pourcentage } }),
  avoir: (id: string, motif: string) => api<Facture>(`/factures/${id}/avoir`, { method: "POST", json: { motif } }),
  paiement: (id: string, payee: boolean) => api<Facture>(`/factures/${id}/paiement`, { method: "POST", json: { payee } }),
  urlPdf: (id: string) => `${API}/factures/${id}/pdf`,
  envoyer: (id: string, envoi: { email: string; message: string; copie: boolean }) =>
    api<Facture>(`/factures/${id}/envoyer`, { method: "POST", json: envoi }),
  relancer: (id: string) => api<Facture>(`/factures/${id}/relancer`, { method: "POST" }),
};

export const STATUTS_FACTURE: Record<StatutFacture, { libelle: string; style: string }> = {
  emise: { libelle: "À payer", style: "bg-blue-100 text-blue-900" },
  payee: { libelle: "Payée", style: "bg-green-100 text-green-800" },
  en_retard: { libelle: "En retard", style: "bg-red-100 text-red-800" },
  annulee: { libelle: "Annulée", style: "bg-slate-100 text-slate-600" },
  avoir: { libelle: "Avoir", style: "bg-purple-100 text-purple-800" },
};

export const NOMS_FACTURE: Record<TypeFacture, string> = { facture: "Facture", acompte: "Acompte", avoir: "Avoir" };
