// Affichage et calculs communs aux pages de devis.
// Les totaux affichés pendant la saisie suivent les mêmes règles que l'API, qui reste la référence.

import type { StatutDevis, StatutLigne } from "@/lib/api";

export const euros = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
export const nombre = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 });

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

export function calculerTotaux(lignes: { quantite: number; prix: number; statut: StatutLigne }[], tauxTva: number) {
  const ht = lignes.filter((l) => COMPTES_DANS_LE_TOTAL.includes(l.statut)).reduce((s, l) => s + totalLigneCentimes(l.quantite, l.prix), 0);
  const tva = Math.round((ht * tauxTva) / 100);
  return {
    ht: ht / 100,
    tva: tva / 100,
    ttc: (ht + tva) / 100,
    aVerifier: lignes.filter((l) => l.statut === "a_verifier").reduce((s, l) => s + totalLigneCentimes(l.quantite, l.prix), 0) / 100,
    aRevoir: lignes.filter((l) => !COMPTES_DANS_LE_TOTAL.includes(l.statut)).length,
  };
}

export function dateCourte(iso: string) {
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
}
