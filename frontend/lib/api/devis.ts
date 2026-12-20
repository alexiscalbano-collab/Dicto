import { API, api } from "./client";
import type { LigneDevis } from "./dictee";

// Devis enregistrés

export type StatutLigne = LigneDevis["statut"] | "valide";
export type StatutDevis = "brouillon" | "envoye" | "accepte" | "refuse";

export type DetailTva = { taux: number; base_ht: number; tva: number };
export type LigneEnregistree = Omit<LigneDevis, "statut" | "source"> & {
  id: string;
  taux_tva: number | null; // vide = taux du devis
  taux_applique: number;
  statut: StatutLigne;
  source: { document_id: string | null; nom: string; extrait: string } | null;
};

export type ResumeDevis = {
  id: string;
  numero: string;
  titre: string;
  client: string;
  statut: StatutDevis;
  total_ht: number;
  total_tva: number;
  total_ttc: number;
  total_a_verifier: number;
  a_revoir: number;
  created_at: string;
  updated_at: string;
};

export type DevisEnregistre = ResumeDevis & {
  adresse: string;
  client_email: string | null;
  delai: string;
  dictee: string;
  taux_tva: number;
  mention_exoneration: string;
  detail_tva: DetailTva[];
  franchise_tva: boolean;
  envoye_le: string | null;
  envoye_a: string | null;
  relance_le: string | null;
  lien_actif: boolean;
  signe_le: string | null;
  signe_par: string | null;
  refuse_le: string | null;
  refus_motif: string | null;
  a_completer_avant_envoi: string[];
  lignes: LigneEnregistree[];
  suggestions: { libelle: string; raison: string }[];
};

/** Ce que l'API attend pour créer ou modifier un devis (les totaux sont recalculés par le serveur). */
export type DevisAEnregistrer = {
  titre: string;
  client: string;
  adresse: string;
  client_email?: string | null;
  delai?: string;
  taux_tva: number;
  mention_exoneration?: string;
  lignes: {
    libelle: string;
    quantite: number;
    unite: string;
    prix_unitaire: number;
    taux_tva?: number | null;
    statut: StatutLigne;
    remarque: string | null;
    source: { document_id: string | null; nom: string; extrait: string } | null;
  }[];
  suggestions: { libelle: string; raison: string }[];
};

export const devisApi = {
  lister: (limite = 50) => api<ResumeDevis[]>(`/devis?limite=${limite}`),
  lire: (id: string) => api<DevisEnregistre>(`/devis/${id}`),
  creer: (devis: DevisAEnregistrer & { dictee: string }) => api<DevisEnregistre>("/devis", { method: "POST", json: devis }),
  modifier: (id: string, devis: DevisAEnregistrer & { statut: StatutDevis }) =>
    api<DevisEnregistre>(`/devis/${id}`, { method: "PUT", json: devis }),
  supprimer: (id: string) => api<void>(`/devis/${id}`, { method: "DELETE" }),
  urlPdf: (id: string, apercu = false) => `${API}/devis/${id}/pdf${apercu ? "?apercu=true" : ""}`,
  envoyer: (id: string, envoi: { email: string; message: string; copie: boolean }) =>
    api<DevisEnregistre>(`/devis/${id}/envoyer`, { method: "POST", json: envoi }),
  lien: (id: string) => api<{ url: string; expire_le: string }>(`/devis/${id}/lien`, { method: "POST" }),
};
