"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { BoutonsSSO } from "@/components/BoutonsSSO";
import { ChoixLangue } from "@/components/ChoixLangue";
import { CaseConditions } from "@/components/CaseConditions";
import { ConfirmationEmail } from "@/components/ConfirmationEmail";
import { LiensLegaux } from "@/components/PageLegale";
import { Bouton, Champ, ChampCode, Erreur, Logo } from "@/components/ui";
import { authApi, MESSAGES_SSO, type Methode2FA, type ReponseConnexion } from "@/lib/api";

const DELAI_RENVOI = 30; // secondes, comme l'API

export default function Connexion() {
  const router = useRouter();
  const [etape, setEtape] = useState<"identifiants" | "code" | "email" | "entreprise">("identifiants");
  const [jetonSSO, setJetonSSO] = useState("");
  const [emailSSO, setEmailSSO] = useState("");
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

  // Retour de Google / Microsoft : #sso=<jeton> (jamais envoyé au serveur ni gardé dans l'historique)
  // ou ?sso_erreur=<code>
  useEffect(() => {
    const jeton = new URLSearchParams(window.location.hash.slice(1)).get("sso");
    const codeErreur = new URLSearchParams(window.location.search).get("sso_erreur");
    if (!jeton && !codeErreur) return;
    window.history.replaceState(null, "", "/connexion");
    let actif = true;
    const suite = jeton
      ? authApi.echangerSSO(jeton)
      : Promise.reject(new Error(MESSAGES_SSO[codeErreur ?? ""] ?? MESSAGES_SSO.invalide));
    suite
      .then((r) => {
        if (!actif) return;
        if (r.etape === "inscription") {
          setJetonSSO(jeton ?? "");
          setEmailSSO(r.email ?? "");
          setEtape("entreprise");
        } else apresIdentification(r);
      })
      .catch((e: unknown) => {
        if (!actif) return;
        setEtape("identifiants");
        setErreur(e instanceof Error ? e.message : "Erreur inconnue");
      });
    return () => {
      actif = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- une seule fois, à l'arrivée sur la page
  }, []);

  function apresIdentification(r: ReponseConnexion) {
    if (r.etape === "email" && r.token_temporaire) {
      setTokenTemporaire(r.token_temporaire);
      setEmailMasque(r.email_masque ?? "");
      setEtape("email");
    } else if (r.etape === "2fa" && r.token_temporaire) {
      setTokenTemporaire(r.token_temporaire);
      setMethode(r.methode ?? "app");
      setEmailMasque(r.email_masque ?? "");
      if (r.methode === "email") setAttente(DELAI_RENVOI);
      setEtape("code");
    } else {
      router.replace("/");
    }
  }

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
      apresIdentification(await authApi.connexion(String(f.get("email")), String(f.get("mot_de_passe"))));
    });
  }

  function creerAvecSSO(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    envoyer(async () => {
      const r = await authApi.inscriptionSSO(
        jetonSSO,
        String(f.get("entreprise")),
        f.get("accepte_conditions") === "on",
      );
      if (r.etape === "complet") router.replace("/metier");
      else apresIdentification(r); // adresse Microsoft pas garantie : code de confirmation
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
    <main className="relative mx-auto flex min-h-screen max-w-sm flex-col gap-8 bg-white px-6 py-16">
      <ChoixLangue className="absolute right-4 top-4" />
      {etape === "email" ? (
        <ConfirmationEmail
          tokenTemporaire={tokenTemporaire}
          emailMasque={emailMasque}
          suite={apresIdentification}
          retour={() => {
            setEtape("identifiants");
            setErreur(null);
          }}
        />
      ) : etape === "entreprise" ? (
        <>
          <div className="flex flex-col gap-2">
            <h1 className="text-2xl font-bold">Dernière étape</h1>
            <p className="text-texte-doux">
              Création du compte Dicto pour <strong className="text-encre">{emailSSO}</strong>. Quel est le nom de votre entreprise ?
            </p>
          </div>
          <form onSubmit={creerAvecSSO} className="flex flex-col gap-4">
            <Erreur message={erreur} />
            <Champ label="Nom de l'entreprise" name="entreprise" autoComplete="organization" minLength={2} required autoFocus />
            <CaseConditions />
            <Bouton type="submit" chargement={chargement} className="min-h-14">
              Créer mon compte
            </Bouton>
            <p className="text-center text-xs text-texte-doux">
              Vos données restent les vôtres : elles ne servent jamais à entraîner une IA.
            </p>
            <button
              type="button"
              onClick={() => {
                setEtape("identifiants");
                setErreur(null);
              }}
              className="min-h-11 text-sm font-medium text-primaire"
            >
              Annuler
            </button>
          </form>
        </>
      ) : etape === "identifiants" ? (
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
            <BoutonsSSO />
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
            <Link href="/mot-de-passe-oublie" className="-mt-2 self-end py-2 text-sm font-medium text-primaire">
              Mot de passe oublié ?
            </Link>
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
          <LiensLegaux />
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
