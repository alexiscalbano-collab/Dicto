"use client";

import Link from "next/link";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Protege } from "@/components/Protege";
import { Logo } from "@/components/ui";

// Données d'exemple en attendant l'étape 3 (devis)
const devisRecents = [
  { titre: "SDB – douche italienne", client: "M. Martin", montant: "1 833,70 €", statut: "Brouillon" },
  { titre: "Remplacement chauffe-eau", client: "Mme Roux", montant: "1 240,00 €", statut: "Envoyé" },
  { titre: "Fuite sous évier", client: "M. Leroy", montant: "185,00 €", statut: "Accepté" },
];

const couleurStatut: Record<string, string> = {
  Brouillon: "bg-slate-100 text-slate-700",
  Envoyé: "bg-blue-100 text-blue-800",
  Accepté: "bg-green-100 text-green-800",
};

function initiales(nom: string) {
  return nom
    .split(/\s+/)
    .slice(0, 2)
    .map((m) => m[0]?.toUpperCase())
    .join("");
}

export default function Accueil() {
  return (
    <Protege>
      {(moi) => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <header className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Logo />
                <span className="text-lg font-bold">Dicto</span>
              </span>
              <Link
                href="/securite"
                aria-label="Mon compte et sécurité"
                className="flex h-11 w-11 items-center justify-center rounded-full border border-bordure bg-fond text-sm font-semibold"
              >
                {initiales(moi.entreprise)}
              </Link>
            </header>

            {!moi.totp_actif && (
              <Link href="/securite" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                <strong>Protégez votre compte :</strong> activez la double authentification →
              </Link>
            )}

            <div>
              <p className="text-sm text-texte-doux">Bonjour, {moi.entreprise}</p>
              <h1 className="text-2xl font-bold">Que voulez-vous faire ?</h1>
            </div>

            <section className="flex flex-col gap-4 rounded-2xl border border-bordure bg-white p-5">
              <div>
                <h2 className="font-semibold">Créer un devis</h2>
                <p className="text-sm text-texte-doux">Décrivez le chantier à l&apos;oral. Le devis est prêt en moins d&apos;une minute.</p>
              </div>
              <Link
                href="/dictee"
                className="flex min-h-14 items-center justify-center rounded-xl bg-primaire font-semibold text-white hover:bg-primaire-fonce"
              >
                Dicter un nouveau devis
              </Link>
            </section>

            <Link href="/documents" className="flex items-center justify-between gap-3 rounded-2xl border border-bordure bg-white p-4">
              <span>
                <span className="block font-semibold">Mes documents</span>
                <span className="block text-sm text-texte-doux">Catalogue, tarifs, anciens devis : la base de vos prix.</span>
              </span>
              <span aria-hidden="true" className="text-xl text-texte-doux">
                ›
              </span>
            </Link>

            <section className="flex flex-col gap-3">
              <h2 className="font-semibold">Devis récents</h2>
              <ul className="divide-y divide-bordure overflow-hidden rounded-2xl border border-bordure bg-white">
                {devisRecents.map((d) => (
                  <li key={d.titre} className="flex items-center justify-between gap-3 px-4 py-3">
                    <div>
                      <p className="font-semibold">{d.titre}</p>
                      <p className="text-sm text-texte-doux">{d.client}</p>
                    </div>
                    <div className="flex flex-col items-end gap-1">
                      <span className="font-semibold">{d.montant}</span>
                      <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${couleurStatut[d.statut]}`}>{d.statut}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}
