import { api } from "./client";

// Dictée

export type EtatTranscription = { disponible: boolean; moteur: string; message: string | null };
export type EtatMoteur = EtatTranscription;

export type LigneDevis = {
  libelle: string;
  quantite: number;
  unite: string;
  prix_unitaire: number;
  total_ht: number;
  statut: "ok" | "a_verifier" | "a_completer";
  remarque: string | null;
  source: { document_id: string; nom: string; extrait: string } | null;
};
export type DevisPropose = {
  titre: string;
  client: string;
  adresse: string;
  delai: string;
  lignes: LigneDevis[];
  suggestions: { libelle: string; raison: string }[];
  taux_tva: number;
  total_ht: number;
  total_tva: number;
  total_ttc: number;
  total_a_verifier: number; // lignes chiffrées mais non vérifiées : hors total
  a_revoir: number;
  moteur: string;
};

export const dicteeApi = {
  etat: () => api<EtatTranscription>("/devis/transcription/etat"),
  transcrire: (audio: Blob) => {
    const donnees = new FormData();
    const extension = audio.type.includes("mp4") ? "mp4" : audio.type.includes("ogg") ? "ogg" : "webm";
    donnees.append("audio", audio, `dictee.${extension}`);
    return api<{ transcription: string }>("/devis/transcrire", { method: "POST", multipart: donnees });
  },
  etatGeneration: () => api<EtatMoteur>("/devis/generation/etat"),
  generer: (transcription: string) => api<DevisPropose>("/devis/generer", { method: "POST", json: { transcription } }),
};
