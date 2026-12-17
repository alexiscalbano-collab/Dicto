"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { BoutonsSSO } from "@/components/BoutonsSSO";
import { CaseConditions } from "@/components/CaseConditions";
import { ChoixMetier } from "@/components/ChoixMetier";
import { LiensLegaux } from "@/components/PageLegale";
import { Bouton, Champ, Erreur, Logo } from "@/components/ui";
import { authApi } from "@/lib/api";
import type { Metier } from "@/lib/metiers";

export default function Inscription() {
  const router = useRouter();
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function creerCompte(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("mot_de_passe") !== f.get("confirmation")) {
      setErreur("Les deux mots de passe ne sont pas identiques.");
      return;
    }
    setErreur(null);
    setChargement(true);
    try {
      await authApi.inscription(
        String(f.get("entreprise")),
        String(f.get("email")),
        String(f.get("mot_de_passe")),
        f.get("accepte_conditions") === "on",
        String(f.get("metier")) as Metier,
      );
      router.replace("/");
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
        <div>
          <h1 className="text-2xl font-bold">Créer votre compte</h1>
          <p className="text-sm text-texte-doux">Vos devis à la voix, à vos prix.</p>
        </div>
      </div>

      <form onSubmit={creerCompte} className="flex flex-col gap-4">
        <Erreur message={erreur} />
        <BoutonsSSO />
        <Champ label="Nom de l'entreprise" name="entreprise" autoComplete="organization" minLength={2} required />
        <ChoixMetier />
        <Champ label="Adresse e-mail" name="email" type="email" autoComplete="email" required />
        <Champ
          label="Mot de passe"
          name="mot_de_passe"
          type="password"
          autoComplete="new-password"
          minLength={12}
          required
          value={mdp}
          onChange={(e) => setMdp(e.target.value)}
          aide={mdp.length < 12 ? `12 caractères minimum (${mdp.length}/12)` : "Mot de passe assez long ✓"}
        />
        <Champ label="Confirmer le mot de passe" name="confirmation" type="password" autoComplete="new-password" required />
        <CaseConditions />
        <Bouton type="submit" chargement={chargement} className="mt-2 min-h-14">
          Créer mon compte
        </Bouton>
        <p className="text-center text-xs text-texte-doux">
          Vos données restent les vôtres : elles ne servent jamais à entraîner une IA.
        </p>
      </form>

      <p className="text-center text-sm text-texte-doux">
        Déjà un compte ?{" "}
        <Link href="/connexion" className="font-semibold text-primaire">
          Se connecter
        </Link>
      </p>
      <LiensLegaux />
    </main>
  );
}
