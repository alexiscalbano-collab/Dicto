"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import QRCode from "qrcode";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Protege } from "@/components/Protege";
import { Bouton, Carte, Champ, ChampCode, Erreur } from "@/components/ui";
import { authApi, type Activation2FA, type Moi, type SessionAppareil } from "@/lib/api";

export default function Securite() {
  return (
    <Protege>
      {(moi, recharger) => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <header className="flex items-center gap-1">
              <Link href="/" aria-label="Retour" className="-ml-3 flex h-11 w-11 items-center justify-center text-xl">
                ←
              </Link>
              <h1 className="text-lg font-semibold">Sécurité du compte</h1>
            </header>
            <p className="text-sm text-texte-doux">
              Connecté en tant que <strong className="text-encre">{moi.email}</strong> ({moi.role}) · {moi.entreprise}
            </p>

            <Link href="/entreprise" className="flex items-center justify-between gap-3 rounded-2xl border border-bordure bg-white p-4">
              <span>
                <span className="block font-semibold">Mon entreprise</span>
                <span className="block text-sm text-texte-doux">Logo, SIRET, assurance, mentions imprimées sur vos devis.</span>
              </span>
              <span aria-hidden="true" className="text-xl text-texte-doux">
                ›
              </span>
            </Link>

            <DoubleAuthentification moi={moi} recharger={recharger} />
            <Appareils />
            <MesDonnees moi={moi} />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

// ---------- 2FA ----------

type Mode = "repos" | "choix" | "app" | "email-adresse" | "email-code" | "desactivation";

function DoubleAuthentification({ moi, recharger }: { moi: Moi; recharger: () => Promise<void> }) {
  const [mode, setMode] = useState<Mode>("repos");
  const [activation, setActivation] = useState<Activation2FA | null>(null);
  const [qr, setQr] = useState<string>("");
  const [emailMasque, setEmailMasque] = useState("");
  const [codeEnvoye, setCodeEnvoye] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function lancer(action: () => Promise<void>) {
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

  function annuler() {
    setMode("repos");
    setActivation(null);
    setCodeEnvoye(false);
    setErreur(null);
    setInfo(null);
  }

  // --- Méthode 1 : appli + QR code ---
  const choisirApp = () =>
    lancer(async () => {
      const a = await authApi.activer2FA();
      setActivation(a);
      setQr(await QRCode.toDataURL(a.otpauth_uri, { width: 220, margin: 1 }));
      setMode("app");
    });

  const confirmerApp = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code"));
    lancer(async () => {
      await authApi.confirmer2FA(code);
      annuler();
      await recharger();
    });
  };

  // --- Méthode 2 : code par e-mail ---
  const envoyerCodeActivation = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email_2fa"));
    lancer(async () => {
      const r = await authApi.activer2FAEmail(email);
      setEmailMasque(r.email_masque);
      setMode("email-code");
    });
  };

  const confirmerEmail = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code"));
    lancer(async () => {
      await authApi.confirmer2FAEmail(code);
      annuler();
      await recharger();
    });
  };

  // --- Désactivation ---
  const recevoirCodeAction = () =>
    lancer(async () => {
      const r = await authApi.envoyerCodeAction();
      setCodeEnvoye(true);
      setInfo(`Code envoyé à ${r.email_masque}.`);
    });

  const desactiver = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    lancer(async () => {
      await authApi.desactiver2FA(String(f.get("mot_de_passe")), String(f.get("code")));
      annuler();
      await recharger();
    });
  };

  const description = !moi.totp_actif
    ? "Un code vous sera demandé à chaque connexion sur un nouvel appareil."
    : moi.methode_2fa === "email"
      ? `Code envoyé par e-mail à ${moi.email_2fa}.`
      : "Code généré par votre appli d'authentification.";

  return (
    <Carte titre="Double authentification">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold">Code de vérification à la connexion</p>
          <p className="text-sm text-texte-doux">{description}</p>
        </div>
        <span
          className={`shrink-0 rounded-md px-2 py-0.5 text-xs font-semibold ${moi.totp_actif ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-900"}`}
        >
          {moi.totp_actif ? "Activée" : "Désactivée"}
        </span>
      </div>
      <Erreur message={erreur} />
      {info && <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">{info}</p>}

      {/* Pas encore activée */}
      {!moi.totp_actif && mode === "repos" && <Bouton onClick={() => setMode("choix")}>Activer la double authentification</Bouton>}

      {mode === "choix" && (
        <div className="flex flex-col gap-3">
          <p className="text-sm font-semibold">Comment voulez-vous recevoir vos codes ?</p>
          <button
            type="button"
            onClick={choisirApp}
            disabled={chargement}
            className="flex flex-col items-start gap-1 rounded-xl border border-slate-300 p-4 text-left hover:border-primaire hover:bg-blue-50"
          >
            <span className="font-semibold">Appli d&apos;authentification (QR code)</span>
            <span className="text-sm text-texte-doux">Google Authenticator, Authy… Le plus sûr, marche même sans réseau.</span>
          </button>
          <button
            type="button"
            onClick={() => setMode("email-adresse")}
            disabled={chargement}
            className="flex flex-col items-start gap-1 rounded-xl border border-slate-300 p-4 text-left hover:border-primaire hover:bg-blue-50"
          >
            <span className="font-semibold">Code par e-mail</span>
            <span className="text-sm text-texte-doux">Vous recevez un code à chaque connexion. Simple, rien à installer.</span>
          </button>
          <Bouton type="button" variante="secondaire" onClick={annuler}>
            Annuler
          </Bouton>
        </div>
      )}

      {mode === "app" && activation && (
        <form onSubmit={confirmerApp} className="flex flex-col gap-4">
          <ol className="flex list-decimal flex-col gap-1 pl-5 text-sm">
            <li>Ouvrez votre appli d&apos;authentification.</li>
            <li>Scannez ce QR code (ou saisissez la clé).</li>
            <li>Entrez le code à 6 chiffres affiché.</li>
          </ol>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {qr && <img src={qr} alt="QR code à scanner avec l'appli d'authentification" className="mx-auto h-55 w-55" />}
          <p className="break-all rounded-lg bg-fond p-2 text-center font-mono text-sm">{activation.secret}</p>
          <ChampCode />
          <div className="flex gap-3">
            <Bouton type="button" variante="secondaire" className="flex-1" onClick={annuler}>
              Annuler
            </Bouton>
            <Bouton type="submit" className="flex-1" chargement={chargement}>
              Activer
            </Bouton>
          </div>
        </form>
      )}

      {mode === "email-adresse" && (
        <form onSubmit={envoyerCodeActivation} className="flex flex-col gap-4">
          <Champ
            label="Adresse e-mail qui recevra les codes"
            name="email_2fa"
            type="email"
            autoComplete="email"
            defaultValue={moi.email}
            required
            aide="Nous allons y envoyer un premier code pour vérifier qu'elle est bien à vous."
          />
          <div className="flex gap-3">
            <Bouton type="button" variante="secondaire" className="flex-1" onClick={annuler}>
              Annuler
            </Bouton>
            <Bouton type="submit" className="flex-1" chargement={chargement}>
              Envoyer le code
            </Bouton>
          </div>
        </form>
      )}

      {mode === "email-code" && (
        <form onSubmit={confirmerEmail} className="flex flex-col gap-4">
          <p className="text-sm">
            Code envoyé à <strong>{emailMasque}</strong>. Il est valable 10 minutes.
          </p>
          <ChampCode autoFocus />
          <div className="flex gap-3">
            <Bouton type="button" variante="secondaire" className="flex-1" onClick={() => setMode("email-adresse")}>
              Changer d&apos;adresse
            </Bouton>
            <Bouton type="submit" className="flex-1" chargement={chargement}>
              Activer
            </Bouton>
          </div>
        </form>
      )}

      {/* Déjà activée */}
      {moi.totp_actif && mode === "repos" && (
        <Bouton variante="secondaire" onClick={() => setMode("desactivation")}>
          Désactiver
        </Bouton>
      )}

      {mode === "desactivation" && (
        <form onSubmit={desactiver} className="flex flex-col gap-4">
          <p className="text-sm text-texte-doux">Pour votre sécurité, confirmez avec votre mot de passe et un code.</p>
          <Champ label="Mot de passe" name="mot_de_passe" type="password" autoComplete="current-password" required />
          {moi.methode_2fa === "email" && !codeEnvoye ? (
            <Bouton type="button" variante="secondaire" onClick={recevoirCodeAction} chargement={chargement}>
              Recevoir un code par e-mail
            </Bouton>
          ) : (
            <ChampCode />
          )}
          <div className="flex gap-3">
            <Bouton type="button" variante="secondaire" className="flex-1" onClick={annuler}>
              Annuler
            </Bouton>
            <Bouton
              type="submit"
              variante="danger"
              className="flex-1"
              chargement={chargement}
              disabled={moi.methode_2fa === "email" && !codeEnvoye}
            >
              Désactiver
            </Bouton>
          </div>
        </form>
      )}
    </Carte>
  );
}

// ---------- Appareils connectés ----------

function nomAppareil(ua: string | null): string {
  if (!ua) return "Appareil inconnu";
  const systeme = /iPhone/.test(ua)
    ? "iPhone"
    : /iPad/.test(ua)
      ? "iPad"
      : /Android/.test(ua)
        ? "Android"
        : /Mac OS X/.test(ua)
          ? "Mac"
          : /Windows/.test(ua)
            ? "PC Windows"
            : /Linux/.test(ua)
              ? "Linux"
              : "Appareil";
  const navigateur = /Edg\//.test(ua)
    ? "Edge"
    : /Firefox\//.test(ua)
      ? "Firefox"
      : /Chrome\//.test(ua)
        ? "Chrome"
        : /Safari\//.test(ua)
          ? "Safari"
          : null;
  return navigateur ? `${systeme} · ${navigateur}` : systeme;
}

function Appareils() {
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionAppareil[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const charger = useCallback(async () => {
    try {
      setSessions(await authApi.sessions());
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }, []);

  useEffect(() => {
    let actif = true;
    authApi.sessions().then(
      (liste) => actif && setSessions(liste),
      (e) => actif && setErreur(e instanceof Error ? e.message : "Erreur inconnue"),
    );
    return () => {
      actif = false;
    };
  }, []);

  async function revoquer(id: string) {
    await authApi.revoquerSession(id);
    await charger();
  }

  async function seDeconnecter() {
    await authApi.deconnexion();
    router.replace("/connexion");
  }

  async function toutDeconnecter() {
    if (!confirm("Déconnecter tous les appareils, y compris celui-ci ?")) return;
    await authApi.revoquerTout();
    router.replace("/connexion");
  }

  return (
    <Carte titre="Appareils connectés">
      <Erreur message={erreur} />
      {!sessions && !erreur && <p className="text-sm text-texte-doux">Chargement…</p>}
      <ul className="-my-2 divide-y divide-bordure">
        {sessions?.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-3 py-3">
            <div>
              <p className="font-semibold">
                {nomAppareil(s.appareil)}
                {s.actuelle && <span className="ml-2 text-xs font-semibold text-green-700">cet appareil</span>}
              </p>
              <p className="text-sm text-texte-doux">
                {new Date(s.derniere_activite).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" })}
              </p>
            </div>
            {!s.actuelle && (
              <button onClick={() => revoquer(s.id)} className="min-h-11 text-sm font-semibold text-primaire">
                Déconnecter
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex flex-col gap-3">
        <Bouton variante="secondaire" onClick={seDeconnecter}>
          Se déconnecter
        </Bouton>
        <Bouton variante="danger" onClick={toutDeconnecter}>
          Déconnecter tous les appareils
        </Bouton>
      </div>
    </Carte>
  );
}

// ---------- Mes données (RGPD) ----------

function MesDonnees({ moi }: { moi: Moi }) {
  const router = useRouter();
  const [suppression, setSuppression] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function telecharger() {
    const data = await authApi.exporter();
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "dicto-mes-donnees.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function supprimer(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("confirmation") !== "SUPPRIMER") {
      setErreur("Tapez SUPPRIMER en majuscules pour confirmer.");
      return;
    }
    setErreur(null);
    setChargement(true);
    try {
      await authApi.supprimerCompte(String(f.get("mot_de_passe")));
      router.replace("/inscription");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
      setChargement(false);
    }
  }

  return (
    <Carte titre="Mes données">
      <p className="text-sm text-texte-doux">Vos données ne servent jamais à entraîner une IA et ne sont partagées avec personne.</p>
      <Bouton variante="secondaire" onClick={telecharger}>
        Télécharger mes données
      </Bouton>

      {!suppression ? (
        <Bouton variante="danger" onClick={() => setSuppression(true)}>
          Supprimer mon compte
        </Bouton>
      ) : (
        <form onSubmit={supprimer} className="flex flex-col gap-4 rounded-xl border border-red-200 bg-red-50 p-4">
          <p className="text-sm text-red-900">
            {moi.role === "patron"
              ? "Toute l'entreprise sera supprimée : comptes, documents et devis. C'est définitif."
              : "Votre compte sera supprimé définitivement."}
          </p>
          <Erreur message={erreur} />
          <Champ label="Mot de passe" name="mot_de_passe" type="password" autoComplete="current-password" required />
          <Champ label='Tapez "SUPPRIMER" pour confirmer' name="confirmation" autoComplete="off" required />
          <div className="flex gap-3">
            <Bouton type="button" variante="secondaire" className="flex-1" onClick={() => setSuppression(false)}>
              Annuler
            </Bouton>
            <Bouton type="submit" variante="danger" className="flex-1" chargement={chargement}>
              Supprimer
            </Bouton>
          </div>
        </form>
      )}
    </Carte>
  );
}
