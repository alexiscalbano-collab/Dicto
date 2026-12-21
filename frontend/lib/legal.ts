/**
 * Informations légales de l'éditeur de Dicto, reprises dans toutes les pages légales.
 * Les valeurs entre crochets sont à compléter (création de la micro-entreprise, domaine) :
 * elles s'affichent en orange tant qu'elles ne sont pas remplies.
 * Après une modification des textes : changer DATE_MISE_A_JOUR ici ET conditions_version côté API
 * (backend/app/config.py), pour que la nouvelle version soit enregistrée à l'inscription.
 */
export const DATE_MISE_A_JOUR = "17 décembre 2026";

// Franchise en base de TVA : le texte de loi cité change le 1er janvier 2027 (TVA recodifiée dans le CIBS,
// ordonnance n° 2026-671 du 27 juillet 2026) ; l'ancienne mention reste admise jusqu'au 30 juin 2028.
// Même règle que l'API (backend/app/services/entreprise.py, mention_franchise).
export function mentionFranchise(jour: Date = new Date()): string {
  return jour >= new Date(2027, 0, 1) ? "TVA non applicable, art. L. 233-3 du CIBS" : "TVA non applicable, art. 293 B du CGI";
}

export const EDITEUR = {
  nom: "Alexis Calbano EI", // « EI » obligatoire juste avant ou après le nom d'un entrepreneur individuel
  personne: "Alexis Calbano",
  statut: "Entrepreneur individuel (micro-entreprise)",
  siret: "[SIRET à compléter]",
  adresse: "[Adresse à compléter]",
  email: "[adresse e-mail de contact à compléter]",
  telephone: "[Téléphone à compléter]",
  tva: mentionFranchise(),
  ville_tribunal: "Toulouse",
};

export const HEBERGEUR = {
  nom: "OVH SAS",
  adresse: "2 rue Kellermann, 59100 Roubaix, France",
  telephone: "1007 (depuis la France)",
  site: "https://www.ovhcloud.com",
};

/**
 * Services qui traitent des données pour Dicto (sous-traitants ultérieurs). À tenir à jour.
 * Si le serveur utilise Groq au lieu de Mistral (LLM_FOURNISSEUR=groq), remplacer la ligne Mistral par :
 * { nom: "Groq, Inc.", role: "Transcription de la dictée et rédaction des brouillons de devis (sans entraînement)",
 *   lieu: "États-Unis (clauses contractuelles types de la Commission européenne)" }
 */
export const SOUS_TRAITANTS = [
  {
    nom: "OVH SAS",
    role: "Hébergement du serveur, de la base de données, des documents et des sauvegardes",
    lieu: "France",
  },
  {
    nom: "Mistral AI",
    role: "Transcription de la dictée et rédaction des brouillons de devis (sans entraînement des modèles)",
    lieu: "France, données traitées dans l'Union européenne",
  },
  {
    nom: "Brevo (Sendinblue SAS)",
    role: "Envoi des e-mails : codes de vérification, liens de connexion, devis envoyés aux clients",
    lieu: "France",
  },
  {
    nom: "Google",
    role: "Connexion avec un compte Google, uniquement si l'utilisateur la choisit (nom et e-mail)",
    lieu: "Union européenne et États-Unis (EU-US Data Privacy Framework)",
  },
];

export const A_COMPLETER = /^\[.*\]$/;
