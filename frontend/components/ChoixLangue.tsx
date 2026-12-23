"use client";

import { useLangue } from "@/components/Traduction";
import { LANGUES_INTERFACE, choisirLangue, estLangue } from "@/lib/i18n/langues";

/** Petit sélecteur de langue de l'interface (les noms des langues restent dans leur propre langue). */
export function ChoixLangue({ className = "" }: { className?: string }) {
  const langue = useLangue();
  return (
    <label className={`flex items-center gap-1.5 text-sm text-texte-doux ${className}`} translate="no">
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
        <circle cx="12" cy="12" r="10" />
        <path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20" />
      </svg>
      <span className="sr-only">Langue / Language</span>
      <select
        value={langue}
        onChange={(e) => estLangue(e.target.value) && choisirLangue(e.target.value)}
        className="min-h-11 rounded-lg border border-bordure bg-white px-2 text-sm text-encre"
      >
        {LANGUES_INTERFACE.map((l) => (
          <option key={l.code} value={l.code}>
            {l.nom}
          </option>
        ))}
      </select>
    </label>
  );
}
