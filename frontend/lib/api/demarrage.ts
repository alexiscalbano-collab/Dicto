import { api } from "./client";

// Démarrage guidé

export type EtapeDemarrage = { cle: "entreprise" | "documents" | "devis"; fait: boolean };
export type Demarrage = {
  etapes: EtapeDemarrage[];
  termine: boolean;
  visible: boolean;
  manquants: string[];
  exemples_charges: number;
};

export const demarrageApi = {
  lire: () => api<Demarrage>("/demarrage"),
  chargerExemples: () => api<Demarrage>("/demarrage/exemples", { method: "POST" }),
  retirerExemples: () => api<Demarrage>("/demarrage/exemples", { method: "DELETE" }),
  masquer: () => api<Demarrage>("/demarrage/masquer", { method: "POST" }),
};
