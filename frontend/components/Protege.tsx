"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { ApiError, authApi, type Moi } from "@/lib/api";

/** Affiche la page seulement si l'utilisateur est connecté, sinon redirige vers /connexion. */
export function Protege({ children }: { children: (moi: Moi, recharger: () => Promise<void>) => ReactNode }) {
  const router = useRouter();
  const [moi, setMoi] = useState<Moi | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const recharger = useCallback(async () => {
    try {
      setMoi(await authApi.moi());
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) router.replace("/connexion");
      else setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }, [router]);

  useEffect(() => {
    recharger();
  }, [recharger]);

  if (erreur) return <p className="p-6 text-center text-red-700">{erreur}</p>;
  if (!moi) return <p className="p-6 text-center text-texte-doux">Chargement…</p>;
  return <>{children(moi, recharger)}</>;
}
