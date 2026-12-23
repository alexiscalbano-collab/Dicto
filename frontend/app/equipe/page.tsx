"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Protege } from "@/components/Protege";
import { Bouton, Champ, Erreur } from "@/components/ui";
import { equipeApi, type Equipe } from "@/lib/api";
import { locale } from "@/lib/i18n/format";

export default function PageEquipe() {
  return (
    <Protege>
      {(moi) => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <header className="flex items-center gap-1">
              <Link href="/securite" aria-label="Retour" className="-ml-3 flex h-11 w-11 items-center justify-center text-xl">
                ←
              </Link>
              <h1 className="text-lg font-semibold">Mon équipe</h1>
            </header>
            {moi.role === "patron" ? (
              <GestionEquipe />
            ) : (
              <p className="rounded-2xl border border-bordure bg-white p-4 text-sm text-texte-doux">
                Seul le responsable de l&apos;entreprise gère l&apos;équipe.
              </p>
            )}
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function GestionEquipe() {
  const [equipe, setEquipe] = useState<Equipe | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  useEffect(() => {
    equipeApi.lire().then(setEquipe, (e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
  }, []);

  async function lancer(action: () => Promise<Equipe>, message?: string) {
    setErreur(null);
    setInfo(null);
    setChargement(true);
    try {
      setEquipe(await action());
      if (message) setInfo(message);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  function inviter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formulaire = e.currentTarget;
    const email = String(new FormData(formulaire).get("email")).trim();
    lancer(async () => {
      const r = await equipeApi.inviter(email);
      formulaire.reset();
      return r;
    }, `Invitation envoyée à ${email}. Le lien est valable 7 jours.`);
  }

  if (!equipe) return erreur ? <Erreur message={erreur} /> : <p role="status">Chargement…</p>;

  return (
    <>
      <p className="text-sm text-texte-doux">
        Vos employés préparent et envoient des devis avec vos documents et vos prix. Ils ne modifient pas « Mon entreprise » et ne
        gèrent pas l&apos;équipe.
      </p>
      <Erreur message={erreur} />
      {info && <p className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm text-green-800">{info}</p>}

      <form onSubmit={inviter} className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
        <Champ label="Inviter par e-mail" name="email" type="email" required maxLength={320} placeholder="prenom@exemple.fr" />
        <Bouton type="submit" chargement={chargement}>
          Envoyer l&apos;invitation
        </Bouton>
      </form>

      <section className="rounded-2xl border border-bordure bg-white">
        <h2 className="px-4 pt-4 font-semibold">Personnes ayant accès</h2>
        <ul className="divide-y divide-bordure">
          {equipe.membres.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate font-medium">
                  <span translate="no">{m.email}</span>
                  {m.moi && <span className="text-texte-doux"> (vous)</span>}
                </p>
                <p className="text-sm text-texte-doux">{m.role === "patron" ? "Responsable" : "Employé"}</p>
              </div>
              {m.role === "employe" && (
                <button
                  type="button"
                  disabled={chargement}
                  onClick={() => {
                    if (window.confirm(`Retirer l'accès de ${m.email} ? Ses devis restent à l'entreprise.`)) lancer(() => equipeApi.retirer(m.id));
                  }}
                  className="min-h-11 shrink-0 text-sm font-medium text-red-700"
                >
                  Retirer
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      {equipe.invitations.length > 0 && (
        <section className="rounded-2xl border border-bordure bg-white">
          <h2 className="px-4 pt-4 font-semibold">Invitations en attente</h2>
          <ul className="divide-y divide-bordure">
            {equipe.invitations.map((i) => (
              <li key={i.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate font-medium"><span translate="no">{i.email}</span></p>
                  <p className="text-sm text-texte-doux">Valable jusqu&apos;au {new Date(i.expire_le).toLocaleDateString(locale())}</p>
                </div>
                <button type="button" disabled={chargement} onClick={() => lancer(() => equipeApi.annuler(i.id))} className="min-h-11 shrink-0 text-sm font-medium text-red-700">
                  Annuler
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
