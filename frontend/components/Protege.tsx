"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { ApiError, authApi, type Moi } from "@/lib/api";

/** Affiche la page seulement si l'utilisateur est connecté, sinon redirige vers /connexion.
 *  À la première connexion du responsable, tant que le métier n'est pas choisi, tout mène à /metier. */
export function Protege({ children, choixMetier = false }: {
  children: (moi: Moi, recharger: () => Promise<void>) => ReactNode;
  choixMetier?: boolean; // page « Quel est votre métier ? » elle-même
}) {
  const router = useRouter();
  const [moi, setMoi] = useState<Moi | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const echec = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) router.replace("/connexion");
      else setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    },
    [router],
  );

  const recharger = useCallback(async () => {
    try {
      setMoi(await authApi.moi());
    } catch (e) {
      echec(e);
    }
  }, [echec]);

  useEffect(() => {
    let actif = true;
    authApi.moi().then(
      (m) => actif && setMoi(m),
      (e) => actif && echec(e),
    );
    return () => {
      actif = false;
    };
  }, [echec]);

  const ailleurs = moi !== null && moi.metier_a_choisir !== choixMetier;
  useEffect(() => {
    if (ailleurs) router.replace(choixMetier ? "/" : "/metier");
  }, [ailleurs, choixMetier, router]);

  if (erreur) return <p className="p-6 text-center text-red-700">{erreur}</p>;
  if (!moi || ailleurs) return <p className="p-6 text-center text-texte-doux">Chargement…</p>;
  return <>{children(moi, recharger)}</>;
}
