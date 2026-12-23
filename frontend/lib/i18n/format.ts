/** Format des dates et des montants selon la langue de l'interface (attribut lang de la page). */
const REGIONS: Record<string, string> = { fr: "fr-FR", en: "en-GB", es: "es-ES", de: "de-DE", it: "it-IT", pt: "pt-PT" };

export function locale(): string {
  const langue = typeof document !== "undefined" ? document.documentElement.lang : "fr";
  return REGIONS[langue] ?? "fr-FR";
}

/** Comme Intl.NumberFormat, mais la langue est lue au moment de formater. */
export function formatNombre(options: Intl.NumberFormatOptions) {
  return { format: (n: number) => new Intl.NumberFormat(locale(), options).format(n) };
}
