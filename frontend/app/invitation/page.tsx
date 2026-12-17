"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { CaseConditions } from "@/components/CaseConditions";
import { LiensLegaux } from "@/components/PageLegale";
import { Bouton, Champ, Erreur, Logo } from "@/components/ui";
import { equipeApi } from "@/lib/api";

export default function Invitation() {
  const router = useRouter();
  const [jeton, setJeton] = useState("");
  const [infos, setInfos] = useState<{ email: string; entreprise: string } | null>(null);
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  // Le lien arrive dans le # de l'adresse : lu, puis effacé de la barre d'adresse
  useEffect(() => {
    const valeur = new URLSearchParams(window.location.hash.slice(1)).get("jeton") ?? "";
    window.history.replaceState(null, "", "/invitation");
    let actif = true;
    equipeApi.infosInvitation(valeur).then(
      (i) => {
        if (!actif) return;
        setJeton(valeur);
        setInfos(i);
      },
      (e) => actif && setErreur(e instanceof Error ? e.message : "Invitation non valable."),
    );
    return () => {
      actif = false;
    };
  }, []);

  async function creer(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("mot_de_passe") !== f.get("confirmation")) {
      setErreur("Les deux mots de passe ne sont pas identiques.");
      return;
    }
    setErreur(null);
    setChargement(true);
    try {
      await equipeApi.accepter(jeton, String(f.get("mot_de_passe")), f.get("accepte_conditions") === "on");
      router.replace("/");
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Erreur inconnue");
      setChargement(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col gap-8 bg-white px-6 py-16">
      <div className="flex flex-col items-center gap-4 text-center">
        <Logo grand />
        <h1 className="text-2xl font-bold">{infos ? `Rejoindre ${infos.entreprise}` : "Invitation"}</h1>
      </div>
      {!infos ? (
        <Erreur message={erreur} />
      ) : (
        <form onSubmit={creer} className="flex flex-col gap-4">
          <p className="text-texte-doux">
            Créez votre mot de passe pour <strong className="text-encre">{infos.email}</strong>.
          </p>
          <Erreur message={erreur} />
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
            Créer mon accès
          </Bouton>
        </form>
      )}
      <LiensLegaux />
    </main>
  );
}
