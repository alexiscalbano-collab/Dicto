"use client";

import Link from "next/link";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Demarrage } from "@/components/Demarrage";
import { ListeDevis } from "@/components/ListeDevis";
import { Protege } from "@/components/Protege";
import { Logo } from "@/components/ui";
import { ChoixLangue } from "@/components/ChoixLangue";
import { metier } from "@/lib/metiers";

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
              <ChoixLangue className="ml-auto mr-3" />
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
              <p className="text-sm text-texte-doux">Bonjour, <span translate="no">{moi.entreprise}</span></p>
              <h1 className="text-2xl font-bold">Que voulez-vous faire ?</h1>
            </div>

            <Demarrage moi={moi} />

            <section className="flex flex-col gap-4 rounded-2xl border border-bordure bg-white p-5">
              <div>
                <h2 className="font-semibold">Créer un devis</h2>
                <p className="text-sm text-texte-doux">Décrivez {metier(moi.metier).quoi} à l&apos;oral. Le devis est prêt en moins d&apos;une minute.</p>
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

            <Link href="/assistant" className="flex items-center justify-between gap-3 rounded-2xl border border-bordure bg-white p-4">
              <span>
                <span className="block font-semibold">Demander à l&apos;assistant</span>
                <span className="block text-sm text-texte-doux">« Quel est mon prix pour un receveur 120 par 90 ? »</span>
              </span>
              <span aria-hidden="true" className="text-xl text-texte-doux">
                ›
              </span>
            </Link>

            <section className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold">Devis récents</h2>
                <Link href="/devis" className="text-sm font-semibold text-primaire underline">
                  Tout voir
                </Link>
              </div>
              <ListeDevis
                limite={5}
                vide={
                  <p className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
                    Vos devis enregistrés apparaîtront ici.
                  </p>
                }
              />
            </section>
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}
