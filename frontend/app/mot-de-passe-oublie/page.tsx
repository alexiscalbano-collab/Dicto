"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Bouton, Champ, Erreur, Logo } from "@/components/ui";
import { authApi } from "@/lib/api";

export default function MotDePasseOublie() {
  const [envoye, setEnvoye] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function demander(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email"));
    setErreur(null);
    setChargement(true);
    try {
      await authApi.motDePasseOublie(email);
      setEnvoye(email);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col gap-8 bg-white px-6 py-16">
      <div className="flex flex-col items-center gap-4 text-center">
        <Logo grand />
        <h1 className="text-2xl font-bold">Mot de passe oublié</h1>
      </div>

      {envoye ? (
        <div className="flex flex-col gap-4">
          <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">
            Si un compte existe pour <strong>{envoye}</strong>, un e-mail vient de partir avec un lien pour choisir un nouveau
            mot de passe. Il est valable 30 minutes.
          </p>
          <p className="text-sm text-texte-doux">Pensez à regarder dans les indésirables.</p>
        </div>
      ) : (
        <form onSubmit={demander} className="flex flex-col gap-4">
          <p className="text-texte-doux">Indiquez l&apos;adresse de votre compte : nous vous envoyons un lien pour en choisir un nouveau.</p>
          <Erreur message={erreur} />
          <Champ label="Adresse e-mail" name="email" type="email" autoComplete="email" required autoFocus />
          <Bouton type="submit" chargement={chargement} className="mt-2 min-h-14">
            Recevoir le lien
          </Bouton>
        </form>
      )}

      <p className="text-center text-sm">
        <Link href="/connexion" className="font-semibold text-primaire">
          Retour à la connexion
        </Link>
      </p>
    </main>
  );
}
