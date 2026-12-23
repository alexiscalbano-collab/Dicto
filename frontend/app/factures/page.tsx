"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { OngletsDevis } from "@/components/OngletsDevis";
import { Protege } from "@/components/Protege";
import { Erreur } from "@/components/ui";
import { facturesApi, NOMS_FACTURE, STATUTS_FACTURE, type ResumeFacture } from "@/lib/api";
import { dateCourte, euros } from "@/lib/devis";

export default function MesFactures() {
  return (
    <Protege>
      {() => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <h1 className="text-2xl font-bold">Mes factures</h1>
            <OngletsDevis actif="factures" />
            <Liste />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Liste() {
  const [factures, setFactures] = useState<ResumeFacture[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    facturesApi.lister().then(setFactures, (e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
  }, []);

  if (erreur) return <Erreur message={erreur} />;
  if (!factures)
    return (
      <p role="status" className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
        Chargement…
      </p>
    );
  if (factures.length === 0)
    return (
      <p className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
        Aucune facture pour l&apos;instant. Ouvrez un devis accepté et cliquez sur « Créer la facture ».
      </p>
    );

  const aEncaisser = factures.filter((f) => f.statut === "emise" || f.statut === "en_retard").reduce((somme, f) => somme + f.a_payer, 0);
  return (
    <>
      {aEncaisser > 0 && (
        <p className="rounded-2xl border border-bordure bg-white p-4 text-sm">
          Reste à encaisser : <strong className="tabular-nums">{euros.format(aEncaisser)}</strong>
        </p>
      )}
      <ul className="divide-y divide-bordure overflow-hidden rounded-2xl border border-bordure bg-white">
        {factures.map((f) => {
          const s = STATUTS_FACTURE[f.statut];
          return (
            <li key={f.id}>
              <Link href={`/factures/${f.id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50">
                <div className="min-w-0">
                  <p className="truncate font-semibold"><span translate="no">{f.titre}</span></p>
                  <p className="truncate text-sm text-texte-doux">
                    {f.type !== "facture" ? `${NOMS_FACTURE[f.type]} · ` : ""}
                    <span translate="no">{f.client}</span> · {f.numero} · {dateCourte(f.date_emission)}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <span className="font-semibold tabular-nums">{euros.format(f.total_ttc)}</span>
                  <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${s.style}`}>{s.libelle}</span>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}
