"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";

import { Protege } from "@/components/Protege";
import { Bouton, Champ, Erreur, Logo } from "@/components/ui";
import { entrepriseApi } from "@/lib/api";
import { METIERS, type Metier } from "@/lib/metiers";

const trait = (d: ReactNode) => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {d}
  </svg>
);

const CHOIX: { valeur: Metier; exemples: string; icone: ReactNode }[] = [
  {
    valeur: "batiment",
    exemples: "Plombier, électricien, maçon, peintre, menuisier…",
    icone: trait(<><path d="M3 21h18" /><path d="M5 21V10l7-5 7 5v11" /><path d="M10 21v-6h4v6" /></>),
  },
  {
    valeur: "comptabilite",
    exemples: "Expert-comptable, gestion, paie…",
    icone: trait(<><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M8 7h8" /><path d="M8 11h2M12 11h2" /><path d="M8 15h2M12 15h2" /><path d="M8 18h8" /></>),
  },
  {
    valeur: "juridique",
    exemples: "Avocat, notaire, commissaire de justice, juriste…",
    icone: trait(<><path d="M12 3v18" /><path d="M5 21h14" /><path d="M4 8h16" /><path d="M6 8l-3 6a3 3 0 0 0 6 0z" /><path d="M18 8l-3 6a3 3 0 0 0 6 0z" /></>),
  },
  {
    valeur: "autre",
    exemples: "Services, conseil, commerce…",
    icone: trait(<><circle cx="5" cy="12" r="1.5" /><circle cx="12" cy="12" r="1.5" /><circle cx="19" cy="12" r="1.5" /></>),
  },
];

export default function PageMetier() {
  return <Protege choixMetier>{(moi) => <Choix entreprise={moi.entreprise} />}</Protege>;
}

function Choix({ entreprise }: { entreprise: string }) {
  const router = useRouter();
  const [choisi, setChoisi] = useState<Metier | null>(null);
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function continuer(e: FormEvent) {
    e.preventDefault();
    if (!choisi) return;
    setErreur(null);
    setChargement(true);
    try {
      await entrepriseApi.choisirMetier(choisi, choisi === "autre" ? precision.trim() : "");
      router.replace("/");
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "L'enregistrement a échoué.");
      setChargement(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col gap-5 px-5 pb-8 pt-12">
      <div className="flex items-center gap-2.5">
        <Logo />
        <span className="text-lg font-bold">Dicto</span>
      </div>
      <div>
        <p className="text-sm text-texte-doux">Bienvenue, {entreprise}</p>
        <h1 className="mt-1 text-2xl font-bold">Quel est votre métier ?</h1>
        <p className="mt-2 text-texte-doux">
          Dicto adapte vos devis à votre activité : vocabulaire, unités, taux de TVA et mentions obligatoires.
        </p>
      </div>

      <form onSubmit={continuer} className="flex flex-1 flex-col gap-4">
        <fieldset className="flex flex-col gap-2.5">
          <legend className="mb-2.5 text-sm text-texte-doux">Choisissez une activité</legend>
          {CHOIX.map((c) => {
            const actif = choisi === c.valeur;
            return (
              <label
                key={c.valeur}
                className={`flex min-h-19 cursor-pointer items-center gap-3.5 rounded-2xl border-2 p-3.5 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-blue-300 ${
                  actif ? "border-primaire bg-blue-50" : "border-bordure bg-white"
                }`}
              >
                <input
                  type="radio"
                  name="metier"
                  value={c.valeur}
                  checked={actif}
                  onChange={() => setChoisi(c.valeur)}
                  className="sr-only"
                />
                <span
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${
                    actif ? "bg-primaire text-white" : "bg-slate-100 text-primaire"
                  }`}
                >
                  {c.icone}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{METIERS[c.valeur].libelle}</span>
                  <span className="mt-0.5 block text-sm text-texte-doux">{c.exemples}</span>
                </span>
                <span
                  aria-hidden="true"
                  className={`h-5.5 w-5.5 shrink-0 rounded-full ${actif ? "border-[7px] border-primaire" : "border-2 border-slate-300"}`}
                />
              </label>
            );
          })}
        </fieldset>

        {choisi === "autre" && (
          <Champ
            id="precision"
            label="Précisez votre activité (facultatif)"
            placeholder="Ex. paysagiste, photographe, formateur"
            value={precision}
            onChange={(e) => setPrecision(e.target.value)}
            maxLength={80}
          />
        )}
        <p className="text-sm text-texte-doux">Vous pourrez le changer plus tard dans Mon entreprise.</p>
        <Erreur message={erreur} />
        <Bouton type="submit" chargement={chargement} disabled={!choisi} className="mt-auto min-h-14">
          Continuer
        </Bouton>
      </form>
    </main>
  );
}
