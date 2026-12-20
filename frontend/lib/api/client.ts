// Client de l'API Dicto.
// La session est dans un cookie httpOnly posé par l'API : on ne stocke AUCUN token côté navigateur.
// Les appels passent par /api (même site), Next.js les transmet à FastAPI (voir next.config.ts).


export const API = "/api"; // adresse de l'API vue du navigateur (liens de téléchargement)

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
export async function messageDeReponse(res: Response): Promise<string> {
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
