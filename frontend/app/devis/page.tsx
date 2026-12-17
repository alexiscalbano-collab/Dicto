"use client";

import Link from "next/link";

import { BarreNavigation } from "@/components/BarreNavigation";
import { OngletsDevis } from "@/components/OngletsDevis";
import { ListeDevis } from "@/components/ListeDevis";
import { Protege } from "@/components/Protege";

export default function MesDevis() {
  return (
    <Protege>
      {() => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <header className="flex items-center justify-between gap-3">
              <h1 className="text-2xl font-bold">Mes devis</h1>
              <Link
                href="/dictee"
                className="flex min-h-11 items-center rounded-xl bg-primaire px-4 text-sm font-semibold text-white hover:bg-primaire-fonce"
              >
                + Nouveau
              </Link>
            </header>
            <OngletsDevis actif="devis" />
            <ListeDevis
              limite={200}
              vide={
                <p className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
                  Aucun devis pour l&apos;instant.{" "}
                  <Link href="/dictee" className="font-semibold text-primaire underline">
                    Dictez votre premier devis
                  </Link>
                  .
                </p>
              }
            />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}
