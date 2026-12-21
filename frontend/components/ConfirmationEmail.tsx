"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { Bouton, ChampCode, Erreur } from "@/components/ui";
import { authApi, type ReponseConnexion } from "@/lib/api";

const DELAI_RENVOI = 30; // secondes, comme l'API

/** « Confirmez votre adresse » : le compte ne s'ouvre qu'avec le code reçu par e-mail. */
export function ConfirmationEmail({ tokenTemporaire, emailMasque, suite, retour }: {
  tokenTemporaire: string;
  emailMasque: string;
  suite: (r: ReponseConnexion) => void;
  retour: () => void;
}) {
  const [attente, setAttente] = useState(DELAI_RENVOI);
  const [erreur, setErreur] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  useEffect(() => {
    if (attente <= 0) return;
    const t = setTimeout(() => setAttente(attente - 1), 1000);
    return () => clearTimeout(t);
  }, [attente]);

  async function agir(action: () => Promise<void>) {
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

  function verifier(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code"));
    agir(async () => suite(await authApi.verifierEmail(tokenTemporaire, code)));
  }

  return (
    <>
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">Confirmez votre adresse</h1>
        <p className="text-texte-doux">
          Nous avons envoyé un code à 6 chiffres à <strong className="text-encre">{emailMasque}</strong>. Il est valable
          10 minutes. Pensez à regarder dans les indésirables.
        </p>
      </div>
      <form onSubmit={verifier} className="flex flex-col gap-4">
        <Erreur message={erreur} />
        {info && <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">{info}</p>}
        <ChampCode autoFocus />
        <Bouton type="submit" chargement={chargement} className="min-h-14">
          Confirmer
        </Bouton>
        <button
          type="button"
          onClick={() =>
            agir(async () => {
              await authApi.renvoyerCodeEmail(tokenTemporaire);
              setAttente(DELAI_RENVOI);
              setInfo(`Nouveau code envoyé à ${emailMasque}.`);
            })
          }
          disabled={attente > 0 || chargement}
          className="min-h-11 text-sm font-medium text-primaire disabled:text-texte-doux"
        >
          {attente > 0 ? `Renvoyer le code dans ${attente} s` : "Renvoyer le code"}
        </button>
        <p className="text-sm text-texte-doux">
          Vous avez déjà un compte avec cette adresse ? Vous recevez alors un e-mail pour vous y retrouver :{" "}
          <Link href="/connexion" className="font-semibold text-primaire">connectez-vous</Link> ou{" "}
          <Link href="/mot-de-passe-oublie" className="font-semibold text-primaire">réinitialisez votre mot de passe</Link>.
        </p>
        <button type="button" onClick={retour} className="min-h-11 text-sm font-medium text-primaire">
          Retour
        </button>
      </form>
    </>
  );
}
