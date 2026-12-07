"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Erreur } from "@/components/ui";
import { devisApi, type ResumeDevis } from "@/lib/api";
import { dateCourte, euros, statutDevis } from "@/lib/devis";

/** Liste des devis enregistrés, du plus récent au plus ancien. */
export function ListeDevis({ limite, vide }: { limite?: number; vide?: React.ReactNode }) {
  const [devis, setDevis] = useState<ResumeDevis[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    devisApi.lister(limite).then(setDevis, (e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
  }, [limite]);

  if (erreur) return <Erreur message={erreur} />;
  if (!devis)
    return (
      <p role="status" className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
        Chargement…
      </p>
    );
  if (devis.length === 0) return <>{vide}</>;

  return (
    <ul className="divide-y divide-bordure overflow-hidden rounded-2xl border border-bordure bg-white">
      {devis.map((d) => {
        const s = statutDevis(d.statut);
        return (
          <li key={d.id}>
            <Link href={`/devis/${d.id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50">
              <div className="min-w-0">
                <p className="truncate font-semibold">{d.titre}</p>
                <p className="truncate text-sm text-texte-doux">
                  {d.client || "Client à préciser"} · {d.numero} · {dateCourte(d.updated_at)}
                </p>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                <span className="font-semibold tabular-nums">{euros.format(d.total_ttc)}</span>
                <span className="flex gap-1">
                  {d.a_revoir > 0 && (
                    <span className="rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
                      {d.a_revoir} à revoir
                    </span>
                  )}
                  <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${s.style}`}>{s.label}</span>
                </span>
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
