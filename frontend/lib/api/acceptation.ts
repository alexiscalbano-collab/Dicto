import { API, api, ApiError, messageDeReponse } from "./client";
import type { DetailTva } from "./devis";

// Acceptation en ligne (page publique, sans compte)

export type DevisPublic = {
  numero: string;
  titre: string;
  entreprise: string;
  client: string;
  adresse: string;
  delai: string;
  lignes: { libelle: string; quantite: number; unite: string; prix_unitaire: number; total_ht: number; taux_tva: number }[];
  total_ht: number;
  total_tva: number;
  total_ttc: number;
  detail_tva: DetailTva[];
  franchise_tva: boolean;
  conditions_paiement: string;
  valable_jusqu_au: string;
  mention_accord: string;
  clients_particuliers: boolean;
  relances_auto: boolean;
  statut: "en_attente" | "accepte" | "refuse";
  signe_le: string | null;
  signe_par: string | null;
};

export const acceptationApi = {
  lire: (jeton: string) => api<DevisPublic>("/public/devis", { method: "POST", json: { jeton } }),
  accepter: (jeton: string, nom: string) =>
    api<DevisPublic>("/public/devis/accepter", { method: "POST", json: { jeton, nom, accepte: true } }),
  refuser: (jeton: string, motif: string) =>
    api<DevisPublic>("/public/devis/refuser", { method: "POST", json: { jeton, motif } }),
  /** Le PDF passe par un POST (le jeton ne doit pas apparaître dans une adresse) : on l'ouvre en blob. */
  pdf: async (jeton: string): Promise<Blob> => {
    const res = await fetch(`${API}/public/devis/pdf`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jeton }),
    });
    if (!res.ok) throw new ApiError(res.status, await messageDeReponse(res));
    return res.blob();
  },
};
