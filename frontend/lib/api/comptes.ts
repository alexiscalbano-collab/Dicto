import type { Metier } from "@/lib/metiers";
import type { CodeFormule } from "./admin";
import { API, api } from "./client";

// Comptes : connexion, double authentification, Google / Microsoft

export type Methode2FA = "app" | "email";
export type Moi = {
  id: string;
  email: string;
  role: "patron" | "employe";
  entreprise: string;
  totp_actif: boolean; // double authentification active
  methode_2fa: Methode2FA | null;
  email_2fa: string | null; // masqué, ex. a***@gmail.com
  metier: Metier;
  metier_a_choisir: boolean; // première connexion du responsable : écran « Quel est votre métier ? »
  a_mot_de_passe: boolean; // false : compte créé avec Google / Microsoft
  comptes_lies: CompteLie[];
  admin: boolean; // administrateur de Dicto
  formule: CodeFormule;
  formule_offerte: boolean;
};
export type FournisseurSSO = "google" | "microsoft";
export type CompteLie = { fournisseur: FournisseurSSO; email: string | null };
export type ReponseConnexion = {
  etape: "complet" | "2fa" | "email" | "inscription"; // email : code de confirmation de l'adresse à saisir
  email?: string; // quand etape = "inscription"
  token_temporaire?: string;
  methode?: Methode2FA;
  email_masque?: string;
};
export type SessionAppareil = { id: string; appareil: string | null; ip: string | null; derniere_activite: string; actuelle: boolean };
export type Activation2FA = { secret: string; otpauth_uri: string };

export const authApi = {
  // Le métier n'est pas demandé ici : il se choisit juste après, sur l'écran « Quel est votre métier ? » (/metier)
  inscription: (entreprise: string, email: string, mot_de_passe: string, accepte_conditions: boolean) =>
    api<ReponseConnexion>("/auth/inscription", {
      method: "POST",
      json: { entreprise, email, mot_de_passe, accepte_conditions },
    }),
  connexion: (email: string, motDePasse: string) =>
    api<ReponseConnexion>("/auth/connexion", { method: "POST", form: { username: email, password: motDePasse } }),
  verification: (token_temporaire: string, code: string) =>
    api<ReponseConnexion>("/auth/verification", { method: "POST", json: { token_temporaire, code } }),
  renvoyerCode: (token_temporaire: string) =>
    api<{ email_masque: string }>("/auth/verification/renvoyer", { method: "POST", json: { token_temporaire } }),
  // Confirmation de l'adresse e-mail (inscription, ou connexion d'un compte pas encore confirmé)
  verifierEmail: (token_temporaire: string, code: string) =>
    api<ReponseConnexion>("/auth/email/verifier", { method: "POST", json: { token_temporaire, code } }),
  renvoyerCodeEmail: (token_temporaire: string) =>
    api<{ ok: boolean }>("/auth/email/renvoyer", { method: "POST", json: { token_temporaire } }),
  moi: () => api<Moi>("/auth/moi"),
  deconnexion: () => api("/auth/deconnexion", { method: "POST" }),

  activer2FA: () => api<Activation2FA>("/auth/2fa/activer", { method: "POST" }),
  confirmer2FA: (code: string) => api("/auth/2fa/confirmer", { method: "POST", json: { code } }),
  activer2FAEmail: (email: string) => api<{ email_masque: string }>("/auth/2fa/email/activer", { method: "POST", json: { email } }),
  confirmer2FAEmail: (code: string) => api("/auth/2fa/email/confirmer", { method: "POST", json: { code } }),
  envoyerCodeAction: () => api<{ email_masque: string }>("/auth/2fa/code-email", { method: "POST" }),
  desactiver2FA: (mot_de_passe: string, code: string) => api("/auth/2fa/desactiver", { method: "POST", json: { mot_de_passe, code } }),

  sessions: () => api<SessionAppareil[]>("/auth/sessions"),
  revoquerSession: (id: string) => api(`/auth/sessions/${id}/revoquer`, { method: "POST" }),
  revoquerTout: () => api("/auth/sessions/revoquer-tout", { method: "POST" }),

  motDePasseOublie: (email: string) => api("/auth/mot-de-passe-oublie", { method: "POST", json: { email } }),
  reinitialiser: (jeton: string, mot_de_passe: string) =>
    api("/auth/reinitialiser", { method: "POST", json: { jeton, mot_de_passe } }),
  definirMotDePasse: (mot_de_passe: string, mot_de_passe_actuel?: string) =>
    api("/auth/mot-de-passe", { method: "POST", json: { mot_de_passe, mot_de_passe_actuel } }),

  // Connexion avec Google / Microsoft (voir backend/app/routers/sso.py)
  fournisseursSSO: () => api<{ nom: FournisseurSSO; libelle: string }[]>("/auth/sso/fournisseurs"),
  echangerSSO: (jeton: string) => api<ReponseConnexion>("/auth/sso/echanger", { method: "POST", json: { jeton } }),
  inscriptionSSO: (jeton: string, entreprise: string, accepte_conditions: boolean) =>
    api<ReponseConnexion>("/auth/sso/inscription", { method: "POST", json: { jeton, entreprise, accepte_conditions } }),
  delierSSO: (fournisseur: FournisseurSSO) => api(`/auth/sso/${fournisseur}`, { method: "DELETE" }),

  exporter: () => api<unknown>("/compte/export"),
  supprimerCompte: (mot_de_passe: string) => api("/compte", { method: "DELETE", json: { mot_de_passe, confirmation: "SUPPRIMER" } }),
};

/** Adresse qui envoie vers Google / Microsoft (navigation complète, pas un appel fetch). */
export function adresseSSO(fournisseur: FournisseurSSO, mode: "connexion" | "lier" = "connexion") {
  return `${API}/auth/sso/${fournisseur}/debut?mode=${mode}`;
}

export const MESSAGES_SSO: Record<string, string> = {
  annule: "Connexion annulée.",
  expire: "La connexion a pris trop de temps. Recommencez.",
  invalide: "La connexion n'a pas pu être vérifiée. Recommencez.",
  compte_existant:
    "Un compte Dicto existe déjà avec cet e-mail. Connectez-vous avec votre mot de passe, puis liez ce compte dans Sécurité.",
  sans_email: "Ce compte ne donne pas d'adresse e-mail. Utilisez une autre méthode.",
  deja_lie: "Ce compte est déjà lié à un autre compte Dicto, ou un compte du même type est déjà lié.",
};
