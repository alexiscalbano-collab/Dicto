import { api } from "./client";
import type { ReponseConnexion } from "./comptes";

// Équipe

export type Equipe = {
  membres: { id: string; email: string; role: "patron" | "employe"; moi: boolean; cree_le: string }[];
  invitations: { id: string; email: string; expire_le: string }[];
};

export const equipeApi = {
  lire: () => api<Equipe>("/equipe"),
  inviter: (email: string) => api<Equipe>("/equipe/invitations", { method: "POST", json: { email } }),
  annuler: (id: string) => api<Equipe>(`/equipe/invitations/${id}`, { method: "DELETE" }),
  retirer: (id: string) => api<Equipe>(`/equipe/membres/${id}`, { method: "DELETE" }),
  infosInvitation: (jeton: string) =>
    api<{ email: string; entreprise: string }>("/auth/invitation/infos", { method: "POST", json: { jeton } }),
  accepter: (jeton: string, mot_de_passe: string, accepte_conditions: boolean) =>
    api<ReponseConnexion>("/auth/invitation", { method: "POST", json: { jeton, mot_de_passe, accepte_conditions } }),
};
