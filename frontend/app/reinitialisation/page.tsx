"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { Bouton, Champ, Erreur, Logo } from "@/components/ui";
import { authApi } from "@/lib/api";

export default function Reinitialisation() {
  const [jeton, setJeton] = useState<string | null>(null);
  const [mdp, setMdp] = useState("");
  const [fini, setFini] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  // Le lien arrive dans le # de l'adresse : on le lit puis on l'efface de la barre d'adresse et de l'historique
  useEffect(() => {
    const valeur = new URLSearchParams(window.location.hash.slice(1)).get("jeton");
    window.history.replaceState(null, "", "/reinitialisation");
    let actif = true;
    Promise.resolve().then(() => actif && setJeton(valeur ?? ""));
    return () => {
      actif = false;
    };
  }, []);

  async function enregistrer(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("mot_de_passe") !== f.get("confirmation")) {
      setErreur("Les deux mots de passe ne sont pas identiques.");
      return;
    }
    setErreur(null);
    setChargement(true);
    try {
      await authApi.reinitialiser(jeton ?? "", String(f.get("mot_de_passe")));
      setFini(true);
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
        <h1 className="text-2xl font-bold">Nouveau mot de passe</h1>
      </div>

      {jeton === null ? null : fini ? (
        <div className="flex flex-col gap-4">
          <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">
            Mot de passe changé. Par sécurité, tous vos appareils ont été déconnectés.
          </p>
          <Link href="/connexion" className="flex min-h-14 items-center justify-center rounded-xl bg-primaire font-semibold text-white">
            Se connecter
          </Link>
        </div>
      ) : jeton === "" ? (
        <p className="text-texte-doux">
          Ce lien est incomplet.{" "}
          <Link href="/mot-de-passe-oublie" className="font-semibold text-primaire">
            Refaire une demande
          </Link>
        </p>
      ) : (
        <form onSubmit={enregistrer} className="flex flex-col gap-4">
          <Erreur message={erreur} />
          <Champ
            label="Nouveau mot de passe"
            name="mot_de_passe"
            type="password"
            autoComplete="new-password"
            minLength={12}
            required
            value={mdp}
            onChange={(e) => setMdp(e.target.value)}
            aide={mdp.length < 12 ? `12 caractères minimum (${mdp.length}/12)` : "Mot de passe assez long ✓"}
          />
          <Champ label="Confirmer" name="confirmation" type="password" autoComplete="new-password" required />
          <Bouton type="submit" chargement={chargement} className="mt-2 min-h-14">
            Enregistrer
          </Bouton>
          {erreur && (
            <Link href="/mot-de-passe-oublie" className="text-center text-sm font-semibold text-primaire">
              Refaire une demande
            </Link>
          )}
        </form>
      )}
    </main>
  );
}
