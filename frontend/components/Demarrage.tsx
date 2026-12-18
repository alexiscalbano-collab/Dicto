"use client";

// Démarrage guidé, sur l'accueil : trois étapes pour un premier devis, et des documents d'exemple en un clic.

import Link from "next/link";
import { useEffect, useState } from "react";

import { Bouton, Erreur } from "@/components/ui";
import { demarrageApi, type Demarrage as Etat, type Moi } from "@/lib/api";

export function Demarrage({ moi }: { moi: Moi }) {
  const [etat, setEtat] = useState<Etat | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  useEffect(() => {
    demarrageApi.lire().then(setEtat, () => setEtat(null));
  }, []);

  if (!etat || !etat.visible) return null;
  const fait = (cle: string) => etat.etapes.find((e) => e.cle === cle)?.fait ?? false;
  const nbFaits = etat.etapes.filter((e) => e.fait).length;

  async function agir(action: () => Promise<Etat>) {
    setErreur(null);
    setChargement(true);
    try {
      setEtat(await action());
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur");
    } finally {
      setChargement(false);
    }
  }

  const etapes = [
    {
      cle: "entreprise",
      titre: "Votre entreprise",
      texte: fait("entreprise")
        ? "Les mentions de vos devis sont complètes."
        : moi.role === "patron"
          ? `Il manque : ${etat.manquants.slice(0, 3).join(", ")}${etat.manquants.length > 3 ? "…" : ""}.`
          : "Le responsable doit compléter « Mon entreprise ».",
      action: moi.role === "patron" && !fait("entreprise") ? { href: "/entreprise", libelle: "Compléter" } : null,
    },
    {
      cle: "documents",
      titre: "Vos documents de prix",
      texte: fait("documents")
        ? etat.exemples_charges
          ? "Documents d'exemple chargés. Ajoutez les vôtres quand vous voulez."
          : "Dicto a de quoi trouver vos prix."
        : "Votre catalogue ou vos tarifs : c'est là que Dicto trouve vos prix.",
      action: !fait("documents") ? { href: "/documents", libelle: "Ajouter" } : null,
    },
    {
      cle: "devis",
      titre: "Votre premier devis",
      texte: fait("devis") ? "C'est fait !" : "Parlez : Dicto prépare le devis avec vos prix.",
      action: !fait("devis") ? { href: "/dictee", libelle: "Dicter" } : null,
    },
  ];

  return (
    <section aria-labelledby="demarrage-titre" className="flex flex-col gap-4 rounded-2xl border border-primaire bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="demarrage-titre" className="font-semibold">
            Bien démarrer
          </h2>
          <p className="text-sm text-texte-doux">{nbFaits} étape{nbFaits > 1 ? "s" : ""} sur 3</p>
        </div>
        <button
          onClick={() => agir(demarrageApi.masquer)}
          className="min-h-11 px-2 text-sm text-texte-doux underline"
          aria-label="Masquer le démarrage guidé"
        >
          Masquer
        </button>
      </div>
      <div className="flex gap-1.5" aria-hidden="true">
        {etat.etapes.map((e) => (
          <span key={e.cle} className={`h-1.5 flex-1 rounded-full ${e.fait ? "bg-primaire" : "bg-bordure"}`} />
        ))}
      </div>
      <ol className="flex flex-col gap-3">
        {etapes.map((e, i) => (
          <li key={e.cle} className="flex items-center gap-3">
            <span
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
                fait(e.cle) ? "bg-green-100 text-green-800" : "bg-blue-50 text-primaire"
              }`}
            >
              {fait(e.cle) ? "✓" : i + 1}
              <span className="sr-only">{fait(e.cle) ? " (fait)" : ""}</span>
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">{e.titre}</span>
              <span className="block text-sm text-texte-doux">{e.texte}</span>
            </span>
            {e.action && (
              <Link
                href={e.action.href}
                className="flex min-h-11 items-center rounded-xl border border-slate-300 px-3 text-sm font-semibold"
              >
                {e.action.libelle}
              </Link>
            )}
          </li>
        ))}
      </ol>
      {!fait("documents") && (
        <div className="flex flex-col gap-2 rounded-xl bg-fond p-3">
          <p className="text-sm">Pas vos documents sous la main ? Essayez Dicto avec des tarifs d&apos;exemple.</p>
          <Bouton variante="secondaire" chargement={chargement} onClick={() => agir(demarrageApi.chargerExemples)}>
            Charger des documents d&apos;exemple
          </Bouton>
        </div>
      )}
      <Erreur message={erreur} />
    </section>
  );
}
