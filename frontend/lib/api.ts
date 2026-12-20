// Client de l'API Dicto.
// La session est dans un cookie httpOnly posé par l'API : on ne stocke AUCUN token côté navigateur.
// Les appels passent par /api (même site), Next.js les transmet à FastAPI (voir next.config.ts).

import type { Metier } from "@/lib/metiers";

const API = "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type Options = Omit<RequestInit, "body"> & { json?: unknown; form?: Record<string, string>; multipart?: FormData };

function messageErreur(detail: unknown): string {
  if (typeof detail === "string") return detail;
  // Erreurs de validation FastAPI : [{ loc: [...], msg: "..." }]
  if (Array.isArray(detail) && detail.length > 0) {
    const champ = String(detail[0]?.loc?.at(-1) ?? "");
    if (champ === "mot_de_passe") return "Le mot de passe doit faire au moins 12 caractères.";
    if (champ === "email") return "Adresse e-mail invalide.";
    if (champ === "code") return "Le code doit contenir 6 chiffres.";
    if (champ === "entreprise") return "Nom d'entreprise trop court.";
    if (champ === "categorie") return "Choisissez une catégorie.";
  }
  return "Vérifiez les champs du formulaire.";
}

/** Message lisible pour une réponse en erreur, même quand le serveur n'a pas renvoyé de JSON. */
async function messageDeReponse(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (data?.detail !== undefined) return messageErreur(data.detail);
  } catch {}
  if (res.status === 413) return "Fichier trop lourd.";
  if (res.status === 429) return "Trop de tentatives, réessayez dans quelques minutes.";
  if (res.status >= 500) return `Erreur du serveur (${res.status}). Réessayez dans un instant ; si ça continue, vérifiez que l'API tourne.`;
  return `Erreur inattendue (${res.status}).`;
}

export async function api<T>(chemin: string, { json, form, multipart, headers, ...reste }: Options = {}): Promise<T> {
  let body: BodyInit | undefined;
  const entetes: Record<string, string> = {};
  if (json !== undefined) {
    body = JSON.stringify(json);
    entetes["Content-Type"] = "application/json";
  } else if (form) {
    body = new URLSearchParams(form);
  } else if (multipart) {
    body = multipart; // le navigateur ajoute lui-même le Content-Type multipart
  }

  let res: Response;
  try {
    res = await fetch(`${API}${chemin}`, {
      credentials: "include", // envoie le cookie de session
      ...reste,
      headers: { ...entetes, ...(headers as Record<string, string>) },
      body,
    });
  } catch {
    throw new ApiError(0, "Impossible de joindre le serveur. Vérifiez votre connexion.");
  }

  if (!res.ok) {
    throw new ApiError(res.status, await messageDeReponse(res));
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

// ---------- Types ----------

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

// ---------- Comptes ----------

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

// ---------- Équipe ----------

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

// ---------- Factures ----------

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

// ---------- Documents ----------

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

// ---------- Dictée ----------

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

// ---------- Devis enregistrés ----------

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

// ---------- Acceptation en ligne (page publique, sans compte) ----------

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

// ---------- Mon entreprise ----------

export type ProfilEntreprise = {
  nom: string;
  metier_precision: string; // pour « Autre activité » : « paysagiste »
  forme_juridique: string;
  capital: string;
  adresse: string;
  code_postal: string;
  ville: string;
  telephone: string;
  email_contact: string | null;
  siret: string;
  immatriculation: string;
  tva_intracom: string;
  franchise_tva: boolean;
  assurance_nom: string;
  assurance_coordonnees: string;
  assurance_contrat: string;
  assurance_zone: string;
  mediateur_nom: string;
  mediateur_site: string;
  validite_jours: number;
  delai_paiement_jours: number;
  metier: Metier;
  clients_particuliers: boolean;
  relances_auto: boolean;
  devis_gratuit: boolean;
  conditions_paiement: string;
  gestion_dechets: string;
};

export type ProfilSortie = ProfilEntreprise & { a_un_logo: boolean; manquants: string[]; modifiable: boolean };

export const entrepriseApi = {
  lire: () => api<ProfilSortie>("/entreprise"),
  modifier: (profil: ProfilEntreprise) => api<ProfilSortie>("/entreprise", { method: "PUT", json: profil }),
  choisirMetier: (metier: Metier, precision: string) =>
    api<ProfilSortie>("/entreprise/metier", { method: "PUT", json: { metier, precision } }),
  envoyerLogo: (fichier: File) => {
    const donnees = new FormData();
    donnees.append("fichier", fichier);
    return api<ProfilSortie>("/entreprise/logo", { method: "POST", multipart: donnees });
  },
  supprimerLogo: () => api<ProfilSortie>("/entreprise/logo", { method: "DELETE" }),
  urlLogo: () => `${API}/entreprise/logo`,
};

// ---------- Assistant ----------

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

// ---------- Formules et administration ----------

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

// ---------- Démarrage guidé ----------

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

// ---------- Prix fournisseurs ----------

export type ReglagesPrix = { fournisseurs: string[]; coef_marge: number };
export type EtatPrix = ReglagesPrix & {
  fournisseurs_detectes: string[];
  internet_disponible: boolean;
  quota_mensuel: number;
  recherches_utilisees: number;
  recherches_restantes: number;
};
export type OffrePrix = {
  fournisseur: string;
  designation: string;
  prix_ht: number | null;
  prix_ttc: number | null;
  prix_reference_ht: number; // prix d'achat HT, pour comparer
  promo: boolean;
  prix_avant_promo: number | null;
  fin_promo: string | null;
  origine: "document" | "internet";
  source: string | null;
  document_id: string | null;
  url: string | null;
  releve_le: string | null;
};
export type LignePrix = {
  ligne_id: string;
  libelle: string;
  quantite: number;
  unite: string;
  prix_actuel: number;
  offres: OffrePrix[];
};
export type ComparaisonPrix = {
  lignes: LignePrix[];
  internet: { demande: boolean; fait: boolean; message: string | null; restantes: number };
  coef_marge: number;
};

export const prixApi = {
  etat: () => api<EtatPrix>("/prix-fournisseurs"),
  regler: (r: ReglagesPrix) => api<EtatPrix>("/prix-fournisseurs", { method: "PUT", json: r }),
  comparer: (devisId: string, internet: boolean) =>
    api<ComparaisonPrix>(`/devis/${devisId}/prix-fournisseurs`, { method: "POST", json: { internet } }),
  reprendre: (devisId: string, ligneId: string, o: OffrePrix) =>
    api<DevisEnregistre>(`/devis/${devisId}/lignes/${ligneId}/prix-fournisseur`, {
      method: "POST",
      json: {
        prix_achat_ht: o.prix_reference_ht,
        fournisseur: o.fournisseur,
        designation: o.designation,
        fin_promo: o.promo ? o.fin_promo : null,
        url: o.url,
      },
    }),
};
