/** Langues de l'interface. Le français est la langue source : les écrans sont écrits en français et traduits à
 *  l'affichage avec un dictionnaire par langue (lib/i18n/dicos). Ajouter une langue = ajouter un dictionnaire. */
export const LANGUES_INTERFACE = [
  { code: "fr", nom: "Français" },
  { code: "en", nom: "English" },
  { code: "es", nom: "Español" },
  { code: "de", nom: "Deutsch" },
  { code: "it", nom: "Italiano" },
  { code: "pt", nom: "Português" },
] as const;
export type LangueInterface = (typeof LANGUES_INTERFACE)[number]["code"];

export const CLE_STOCKAGE = "dicto-langue";
export const EVENEMENT = "dicto-langue";

export function estLangue(x: unknown): x is LangueInterface {
  return LANGUES_INTERFACE.some((l) => l.code === x);
}

/** Langue choisie, sinon celle du navigateur si on la propose, sinon le français. */
export function langueCourante(): LangueInterface {
  try {
    const choisie = localStorage.getItem(CLE_STOCKAGE);
    if (estLangue(choisie)) return choisie;
  } catch {
    // stockage indisponible (navigation privée stricte) : on suit le navigateur
  }
  const navigateur = (typeof navigator !== "undefined" ? navigator.language : "fr").slice(0, 2).toLowerCase();
  return estLangue(navigateur) ? navigateur : "fr";
}

export function choisirLangue(langue: LangueInterface) {
  try {
    localStorage.setItem(CLE_STOCKAGE, langue);
  } catch {
    // sans stockage, le choix vaut pour cette page seulement
  }
  window.dispatchEvent(new CustomEvent(EVENEMENT, { detail: langue }));
}

/** Script lancé avant l'affichage : masque la page le temps de la traduire (pas de flash en français).
 *  Doit rester autonome (aucun import) : il est injecté tel quel dans le <head>. */
export const SCRIPT_AVANT_AFFICHAGE = `(function(){try{var l=localStorage.getItem("${CLE_STOCKAGE}");if(!l){var n=(navigator.language||"fr").slice(0,2).toLowerCase();l=${JSON.stringify(
  ["en", "es", "de", "it", "pt"],
)}.indexOf(n)>=0?n:"fr";}if(l!=="fr"){var h=document.documentElement;h.lang=l;h.setAttribute("data-traduction","attente");setTimeout(function(){h.removeAttribute("data-traduction");},2500);}}catch(e){}})();`;
