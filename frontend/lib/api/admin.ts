import type { Metier } from "@/lib/metiers";
import { api } from "./client";

// Formules et administration

export type CodeFormule = "decouverte" | "solo" | "pro" | "equipe" | "entreprise";
export const NOMS_FORMULE: Record<CodeFormule, string> = {
  decouverte: "Découverte",
  solo: "Solo",
  pro: "Pro",
  equipe: "Équipe",
  entreprise: "Entreprise",
};

export type StatistiquesAdmin = {
  entreprises: number;
  utilisateurs: number;
  entreprises_actives_30j: number;
  nouvelles_30j: number;
  devis: number;
  factures: number;
  documents: number;
  par_formule: Record<CodeFormule, number>;
  offertes: number;
  suspendues: number;
  revenu_mensuel_estime: number;
};
export type EntrepriseAdmin = {
  id: string;
  nom: string;
  metier: Metier;
  created_at: string;
  formule: CodeFormule;
  formule_offerte: boolean;
  suspendue: boolean;
  utilisateurs: number;
  devis: number;
  factures: number;
  documents: number;
  derniere_activite: string | null;
};
export type UtilisateurAdmin = {
  id: string;
  email: string;
  role: "patron" | "employe";
  deux_facteurs: boolean;
  created_at: string;
  derniere_connexion: string | null;
  appareils_connectes: number;
};
export type EntrepriseAdminDetail = EntrepriseAdmin & {
  siret: string | null;
  ville: string | null;
  suspendue_le: string | null;
  suspension_motif: string | null;
  devis_30j: number;
  utilisateurs_liste: UtilisateurAdmin[];
};
export type LigneJournal = {
  created_at: string;
  admin_email: string;
  action: string;
  entreprise_id: string | null;
  entreprise: string | null;
  detail: string | null;
};

export const adminApi = {
  statistiques: () => api<StatistiquesAdmin>("/admin/statistiques"),
  entreprises: (q = "") => api<EntrepriseAdmin[]>(`/admin/entreprises?q=${encodeURIComponent(q)}`),
  entreprise: (id: string) => api<EntrepriseAdminDetail>(`/admin/entreprises/${id}`),
  formule: (id: string, formule: CodeFormule, offerte: boolean) =>
    api<EntrepriseAdminDetail>(`/admin/entreprises/${id}/formule`, { method: "PUT", json: { formule, offerte } }),
  suspendre: (id: string, motif: string) =>
    api<EntrepriseAdminDetail>(`/admin/entreprises/${id}/suspendre`, { method: "POST", json: { motif } }),
  reactiver: (id: string) => api<EntrepriseAdminDetail>(`/admin/entreprises/${id}/reactiver`, { method: "POST" }),
  deconnecter: (id: string) => api<EntrepriseAdminDetail>(`/admin/utilisateurs/${id}/deconnecter`, { method: "POST" }),
  retirer2fa: (id: string, motif: string) =>
    api<EntrepriseAdminDetail>(`/admin/utilisateurs/${id}/retirer-2fa`, { method: "POST", json: { motif } }),
  journal: () => api<LigneJournal[]>("/admin/journal"),
};
