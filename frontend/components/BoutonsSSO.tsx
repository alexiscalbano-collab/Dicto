"use client";

import { useEffect, useState } from "react";

import { adresseSSO, authApi, type FournisseurSSO } from "@/lib/api";

function Icone({ nom }: { nom: FournisseurSSO }) {
  if (nom === "microsoft")
    return (
      <svg aria-hidden viewBox="0 0 20 20" className="h-5 w-5">
        <rect x="1" y="1" width="8.5" height="8.5" fill="#f25022" />
        <rect x="10.5" y="1" width="8.5" height="8.5" fill="#7fba00" />
        <rect x="1" y="10.5" width="8.5" height="8.5" fill="#00a4ef" />
        <rect x="10.5" y="10.5" width="8.5" height="8.5" fill="#ffb900" />
      </svg>
    );
  return (
    <svg aria-hidden viewBox="0 0 48 48" className="h-5 w-5">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}

/** Boutons « Continuer avec Google / Microsoft ». N'affiche que les fournisseurs configurés sur le serveur. */
export function BoutonsSSO() {
  const [fournisseurs, setFournisseurs] = useState<{ nom: FournisseurSSO; libelle: string }[]>([]);

  useEffect(() => {
    let actif = true;
    authApi
      .fournisseursSSO()
      .then((liste) => actif && setFournisseurs(liste))
      .catch(() => {});
    return () => {
      actif = false;
    };
  }, []);

  if (fournisseurs.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      {fournisseurs.map((f) => (
        // Lien classique : le navigateur part chez Google / Microsoft puis revient sur Dicto
        <a
          key={f.nom}
          href={adresseSSO(f.nom)}
          className="flex min-h-12 items-center justify-center gap-3 rounded-xl border border-slate-300 bg-white px-4 font-medium text-encre hover:bg-slate-50"
        >
          <Icone nom={f.nom} />
          Continuer avec {f.libelle}
        </a>
      ))}
      <div className="flex items-center gap-3 text-xs text-texte-doux">
        <span className="h-px flex-1 bg-slate-200" />
        ou avec votre e-mail
        <span className="h-px flex-1 bg-slate-200" />
      </div>
    </div>
  );
}
