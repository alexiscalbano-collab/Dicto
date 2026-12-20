import { api } from "./client";

// Assistant

export type ReponseAssistant = {
  reponse: string;
  trouve: boolean;
  verifie: boolean;
  sources: { document_id: string; nom: string; contexte: string; extrait: string }[];
  moteur: string | null;
};

export const assistantApi = {
  demander: (question: string) => api<ReponseAssistant>("/assistant", { method: "POST", json: { question } }),
};
