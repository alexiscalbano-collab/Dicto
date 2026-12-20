import { API, api } from "./client";

// Documents

export type Categorie = "tarifs" | "fournisseur" | "ancien_devis" | "legal" | "autre";
export type DocumentArtisan = {
  id: string;
  nom: string;
  categorie: Categorie;
  extension: string;
  taille: number;
  statut: "pret" | "vide" | "erreur";
  message: string | null;
  nb_caracteres: number;
  nb_morceaux: number; // passages indexés pour la recherche
  a_preparer: boolean; // lisible mais pas encore (ou plus) indexé pour la recherche
  created_at: string;
};
export type DocumentDetail = DocumentArtisan & { apercu: string | null; apercu_tronque: boolean };
export type ResultatRecherche = {
  document_id: string;
  nom: string;
  categorie: Categorie;
  contexte: string;
  contenu: string;
  score: number;
};

export const documentsApi = {
  lister: () => api<DocumentArtisan[]>("/documents"),
  detail: (id: string) => api<DocumentDetail>(`/documents/${id}`),
  envoyer: (fichier: File, categorie: Categorie) => {
    const donnees = new FormData();
    donnees.append("fichier", fichier);
    donnees.append("categorie", categorie);
    return api<DocumentArtisan>("/documents", { method: "POST", multipart: donnees });
  },
  changerCategorie: (id: string, categorie: Categorie) =>
    api<DocumentArtisan>(`/documents/${id}`, { method: "PATCH", json: { categorie } }),
  supprimer: (id: string) => api(`/documents/${id}`, { method: "DELETE" }),
  urlFichier: (id: string) => `${API}/documents/${id}/fichier`,
  rechercher: (q: string, k = 5) => api<ResultatRecherche[]>(`/documents/recherche?${new URLSearchParams({ q, k: String(k) })}`),
  reindexer: () => api<{ documents: number; passages: number }>("/documents/reindexer", { method: "POST" }),
};
