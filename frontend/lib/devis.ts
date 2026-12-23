// Affichage et calculs communs aux pages de devis.
// Les totaux affichés pendant la saisie suivent les mêmes règles que l'API, qui reste la référence.

import type { StatutDevis, StatutLigne } from "@/lib/api";
import { formatNombre, locale } from "@/lib/i18n/format";

export const euros = formatNombre({ style: "currency", currency: "EUR" });
export const nombre = formatNombre({ maximumFractionDigits: 3 });

export const BADGES_LIGNE: Record<StatutLigne, { texte: string; style: string }> = {
  ok: { texte: "Prix vérifié", style: "bg-green-100 text-green-800" },
  valide: { texte: "Validé", style: "bg-blue-100 text-blue-800" },
  a_verifier: { texte: "À vérifier", style: "bg-amber-100 text-amber-900" },
  a_completer: { texte: "Prix à compléter", style: "bg-red-100 text-red-800" },
};

export const STATUTS_DEVIS: { valeur: StatutDevis; label: string; style: string }[] = [
  { valeur: "brouillon", label: "Brouillon", style: "bg-slate-100 text-slate-700" },
  { valeur: "envoye", label: "Envoyé", style: "bg-blue-100 text-blue-800" },
  { valeur: "accepte", label: "Accepté", style: "bg-green-100 text-green-800" },
  { valeur: "refuse", label: "Refusé", style: "bg-red-100 text-red-800" },
];

export const statutDevis = (s: StatutDevis) => STATUTS_DEVIS.find((x) => x.valeur === s) ?? STATUTS_DEVIS[0];

/** « 42,5 », « 42.50 » ou « 1 240 » → 42.5 / 1240 ; NaN si ce n'est pas un nombre. */
export function lireNombre(texte: string): number {
  const propre = texte.replace(/[\s  €]/g, "").replace(",", ".");
  return propre === "" || !/^\d*\.?\d*$/.test(propre) ? NaN : Number(propre);
}

export const ecrireNombre = (n: number) => String(n).replace(".", ",");

export const COMPTES_DANS_LE_TOTAL: StatutLigne[] = ["ok", "valide"];

export function totalLigneCentimes(quantite: number, prix: number) {
  if (!Number.isFinite(quantite) || !Number.isFinite(prix)) return 0;
  return Math.round(quantite * Math.round(prix * 100));
}

export const TAUX_TVA = [0, 2.1, 5.5, 10, 20];

/** Totaux avec la TVA arrondie par taux, comme l'API. taux : celui de la ligne, ou à défaut tauxTva (0 en franchise). */
export function calculerTotaux(
  lignes: { quantite: number; prix: number; statut: StatutLigne; taux?: number | null }[],
  tauxTva: number,
  franchise = false,
) {
  const bases = new Map<number, number>();
  let ht = 0;
  for (const l of lignes.filter((x) => COMPTES_DANS_LE_TOTAL.includes(x.statut))) {
    const montant = totalLigneCentimes(l.quantite, l.prix);
    const taux = franchise ? 0 : (l.taux ?? tauxTva);
    bases.set(taux, (bases.get(taux) ?? 0) + montant);
    ht += montant;
  }
  if (bases.size === 0) bases.set(franchise ? 0 : tauxTva, 0);
  const detail = [...bases.entries()]
    .sort(([a], [b]) => a - b)
    .map(([taux, base]) => ({ taux, base_ht: base / 100, tva: Math.round((base * taux) / 100) / 100 }));
  const tva = detail.reduce((s, d) => s + Math.round(d.tva * 100), 0);
  return {
    ht: ht / 100,
    tva: tva / 100,
    ttc: (ht + tva) / 100,
    detail,
    aVerifier: lignes.filter((l) => l.statut === "a_verifier").reduce((s, l) => s + totalLigneCentimes(l.quantite, l.prix), 0) / 100,
    aRevoir: lignes.filter((l) => !COMPTES_DANS_LE_TOTAL.includes(l.statut)).length,
  };
}

export function dateCourte(iso: string) {
  return new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "short" });
}
