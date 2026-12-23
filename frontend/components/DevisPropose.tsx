"use client";

import { useState } from "react";

import { PassageSurligne } from "@/components/PassageSurligne";
import type { DevisPropose as Devis, LigneDevis } from "@/lib/api";
import { formatNombre } from "@/lib/i18n/format";

const euros = formatNombre({ style: "currency", currency: "EUR" });
const nombre = formatNombre({ maximumFractionDigits: 2 });

const BADGES: Record<LigneDevis["statut"], { texte: string; style: string }> = {
  ok: { texte: "Prix vérifié", style: "bg-green-100 text-green-800" },
  a_verifier: { texte: "À vérifier", style: "bg-amber-100 text-amber-900" },
  a_completer: { texte: "Prix à compléter", style: "bg-red-100 text-red-800" },
};

/** Brouillon de devis proposé par l'IA : chaque prix montre d'où il vient. */
export function DevisPropose({ devis }: { devis: Devis }) {
  return (
    <section aria-labelledby="titre-devis" className="flex flex-col gap-4">
      <div className="rounded-2xl border border-bordure bg-white p-4">
        <p className="text-xs font-semibold tracking-wide text-texte-doux uppercase">Brouillon de devis</p>
        <h2 id="titre-devis" className="text-xl font-bold">
          <span translate="no">{devis.titre}</span>
        </h2>
        <p className="text-sm text-texte-doux">
          {devis.client || "Client non précisé"}
          {devis.adresse && ` · ${devis.adresse}`}
        </p>
        {devis.delai && <p className="text-sm text-texte-doux">Délai : {devis.delai}</p>}
      </div>

      {devis.a_revoir > 0 ? (
        <p role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>{devis.a_revoir === 1 ? "1 ligne à revoir" : `${devis.a_revoir} lignes à revoir`}</strong> : prix ou
          quantité à confirmer, poste que vous n&apos;avez pas dicté, ou poste dicté sans prix dans vos documents. Rien n&apos;est compté sans être vérifié.
        </p>
      ) : (
        <p role="status" className="rounded-2xl border border-green-200 bg-green-50 p-4 text-sm text-green-900">
          <strong>Tous les prix viennent de vos documents.</strong>
        </p>
      )}

      <ul className="divide-y divide-bordure overflow-hidden rounded-2xl border border-bordure bg-white">
        {devis.lignes.map((l, i) => (
          <Ligne key={i} ligne={l} />
        ))}
      </ul>

      <dl className="flex flex-col gap-1.5 rounded-2xl border border-bordure bg-white p-4 text-sm">
        <div className="flex justify-between">
          <dt className="text-texte-doux">{devis.a_revoir > 0 ? "Total HT (prix vérifiés)" : "Total HT"}</dt>
          <dd className="font-semibold tabular-nums">{euros.format(devis.total_ht)}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-texte-doux">TVA {nombre.format(devis.taux_tva)} %</dt>
          <dd className="tabular-nums">{euros.format(devis.total_tva)}</dd>
        </div>
        <div className="mt-1 flex justify-between border-t border-bordure pt-2.5 text-base">
          <dt className="font-semibold">Total TTC</dt>
          <dd className="font-bold tabular-nums">{euros.format(devis.total_ttc)}</dd>
        </div>
        {devis.total_a_verifier > 0 && (
          <p className="mt-1 rounded-lg bg-amber-50 px-3 py-2 text-amber-900">
            + {euros.format(devis.total_a_verifier)} HT de lignes à vérifier, <strong>non comptées</strong> dans le total.
          </p>
        )}
      </dl>

      {devis.suggestions.length > 0 && (
        <section className="flex flex-col gap-2 rounded-2xl border border-bordure bg-white p-4">
          <h3 className="font-semibold">Souvent dans vos devis, pas dans celui-ci</h3>
          <ul className="flex flex-col gap-2 text-sm">
            {devis.suggestions.map((s) => (
              <li key={s.libelle}>
                <span className="font-semibold"><span translate="no">{s.libelle}</span></span>
                {s.raison && <span className="block text-texte-doux"><span translate="no">{s.raison}</span></span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}

function Ligne({ ligne: l }: { ligne: LigneDevis }) {
  const [ouvert, setOuvert] = useState(false);
  const badge = BADGES[l.statut];
  return (
    <li className="flex flex-col gap-2 p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="font-semibold"><span translate="no">{l.libelle}</span></p>
        <p className={`shrink-0 font-semibold tabular-nums ${l.statut === "a_verifier" ? "text-texte-doux" : ""}`}>
          {l.statut === "a_completer" ? "—" : euros.format(l.total_ht)}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm text-texte-doux">
        <span className="tabular-nums">
          {nombre.format(l.quantite)} {l.unite} × {l.statut === "a_completer" ? "?" : euros.format(l.prix_unitaire)}
        </span>
        <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${badge.style}`}>{badge.texte}</span>
      </div>
      {l.remarque && <p className="text-sm text-texte-doux">{l.remarque}</p>}
      {l.source && (
        <>
          <button
            onClick={() => setOuvert(!ouvert)}
            aria-expanded={ouvert}
            className="self-start text-left text-sm font-semibold text-primaire underline"
          >
            {ouvert ? "Masquer la source" : `Source : ${l.source.nom}`}
          </button>
          {ouvert && <PassageSurligne contenu={l.source.extrait} question={`${l.libelle} ${l.prix_unitaire}`} />}
        </>
      )}
    </li>
  );
}
