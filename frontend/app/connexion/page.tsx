"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Bouton, Champ, ChampCode, Erreur, Logo } from "@/components/ui";
import { authApi, type Methode2FA } from "@/lib/api";

const DELAI_RENVOI = 30; // secondes, comme l'API

export default function Connexion() {
  const router = useRouter();
  const [etape, setEtape] = useState<"identifiants" | "code">("identifiants");
  const [tokenTemporaire, setTokenTemporaire] = useState("");
  const [methode, setMethode] = useState<Methode2FA>("app");
  const [emailMasque, setEmailMasque] = useState("");
  const [attente, setAttente] = useState(0);
  const [info, setInfo] = useState<string | null>(null);
  const [voirMdp, setVoirMdp] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  // Compte à rebours avant de pouvoir renvoyer le code
  useEffect(() => {
    if (attente <= 0) return;
    const t = setTimeout(() => setAttente(attente - 1), 1000);
    return () => clearTimeout(t);
  }, [attente]);

  async function envoyer(action: () => Promise<void>) {
    setErreur(null);
    setInfo(null);
    setChargement(true);
    try {
      await action();
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  function seConnecter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    envoyer(async () => {
      const r = await authApi.connexion(String(f.get("email")), String(f.get("mot_de_passe")));
      if (r.etape === "2fa" && r.token_temporaire) {
        setTokenTemporaire(r.token_temporaire);
        setMethode(r.methode ?? "app");
        setEmailMasque(r.email_masque ?? "");
        if (r.methode === "email") setAttente(DELAI_RENVOI);
        setEtape("code");
      } else {
        router.replace("/");
      }
    });
  }

  function verifierCode(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code"));
    envoyer(async () => {
      await authApi.verification(tokenTemporaire, code);
      router.replace("/");
    });
  }

  function renvoyer() {
    envoyer(async () => {
      await authApi.renvoyerCode(tokenTemporaire);
      setAttente(DELAI_RENVOI);
      setInfo(`Nouveau code envoyé à ${emailMasque}.`);
    });
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col gap-8 bg-white px-6 py-16">
      {etape === "identifiants" ? (
        <>
          <div className="flex flex-col items-center gap-4 text-center">
            <Logo grand />
            <div>
              <h1 className="text-2xl font-bold">Connexion à Dicto</h1>
              <p className="text-sm text-texte-doux">Accédez à vos devis et documents.</p>
            </div>
          </div>

          <form onSubmit={seConnecter} className="flex flex-col gap-4">
            <Erreur message={erreur} />
            <Champ label="Adresse e-mail" name="email" type="email" autoComplete="email" required />
            <Champ
              label="Mot de passe"
              name="mot_de_passe"
              type={voirMdp ? "text" : "password"}
              autoComplete="current-password"
              required
              action={
                <button type="button" onClick={() => setVoirMdp(!voirMdp)} className="min-h-11 text-sm font-medium text-primaire">
                  {voirMdp ? "Masquer" : "Afficher"}
                </button>
              }
            />
            <Bouton type="submit" chargement={chargement} className="mt-2 min-h-14">
              Se connecter
            </Bouton>
          </form>

          <p className="text-center text-sm text-texte-doux">
            Pas encore de compte ?{" "}
            <Link href="/inscription" className="font-semibold text-primaire">
              Créer un compte
            </Link>
          </p>
        </>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <h1 className="text-2xl font-bold">Vérification en 2 étapes</h1>
            <p className="text-texte-doux">
              {methode === "email" ? (
                <>
                  Nous avons envoyé un code à 6 chiffres à <strong className="text-encre">{emailMasque}</strong>. Il est valable 10 minutes.
                </>
              ) : (
                "Ouvrez votre appli d'authentification et saisissez le code affiché pour Dicto."
              )}
            </p>
          </div>
          <form onSubmit={verifierCode} className="flex flex-col gap-4">
            <Erreur message={erreur} />
            {info && <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">{info}</p>}
            <ChampCode autoFocus />
            <Bouton type="submit" chargement={chargement} className="min-h-14">
              Vérifier
            </Bouton>
            {methode === "email" && (
              <button
                type="button"
                onClick={renvoyer}
                disabled={attente > 0 || chargement}
                className="min-h-11 text-sm font-medium text-primaire disabled:text-texte-doux"
              >
                {attente > 0 ? `Renvoyer le code dans ${attente} s` : "Renvoyer le code"}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setEtape("identifiants");
                setErreur(null);
                setInfo(null);
              }}
              className="min-h-11 text-sm font-medium text-primaire"
            >
              Retour
            </button>
          </form>
        </>
      )}
    </main>
  );
}
