"use client";

// Espace d'administration de Dicto : comptes clients, formules, statistiques. Des chiffres, jamais le contenu des clients.

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Protege } from "@/components/Protege";
import { Bouton, Erreur } from "@/components/ui";
import {
  adminApi,
  NOMS_FORMULE,
  type CodeFormule,
  type EntrepriseAdmin,
  type EntrepriseAdminDetail,
  type LigneJournal,
  type StatistiquesAdmin,
} from "@/lib/api";

const euros = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const jour = (d: string | null) => (d ? new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "—");
const FORMULES = Object.keys(NOMS_FORMULE) as CodeFormule[];
const ACTIONS: Record<string, string> = {
  formule: "Formule",
  suspension: "Suspension",
  reactivation: "Réactivation",
  deconnexion: "Déconnexion",
  retrait_2fa: "2FA retirée",
};

export default function PageAdmin() {
  return (
    <Protege>
      {(moi) =>
        moi.admin ? (
          <Admin />
        ) : (
          <main className="mx-auto max-w-md p-5">
            <p>Cette page n&apos;existe pas.</p>
          </main>
        )
      }
    </Protege>
  );
}

function Admin() {
  const [onglet, setOnglet] = useState<"comptes" | "journal">("comptes");
  const [stats, setStats] = useState<StatistiquesAdmin | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const recharger = useCallback(() => {
    adminApi.statistiques().then(setStats, (e) => setErreur(e instanceof Error ? e.message : "Erreur"));
  }, []);
  useEffect(recharger, [recharger]);

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 p-5 pb-16">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1">
          <Link href="/securite" aria-label="Retour" className="-ml-3 flex h-11 w-11 items-center justify-center text-xl">
            ←
          </Link>
          <h1 className="text-xl font-bold">Administration de Dicto</h1>
        </div>
        <nav className="flex gap-2" aria-label="Sections">
          {(["comptes", "journal"] as const).map((o) => (
            <button
              key={o}
              onClick={() => setOnglet(o)}
              aria-pressed={onglet === o}
              className={`min-h-11 rounded-xl px-4 font-semibold ${onglet === o ? "bg-primaire text-white" : "border border-bordure bg-white"}`}
            >
              {o === "comptes" ? "Comptes" : "Journal"}
            </button>
          ))}
        </nav>
      </header>

      {erreur ? (
        <div className="flex flex-col gap-3">
          <Erreur message={erreur} />
          {erreur.includes("double authentification") && (
            <Link href="/securite" className="font-semibold text-primaire underline">
              Activer la double authentification
            </Link>
          )}
        </div>
      ) : (
        <>
          {stats && <Statistiques s={stats} />}
          {onglet === "comptes" ? <Comptes apresAction={recharger} /> : <Journal />}
        </>
      )}
    </main>
  );
}

function Statistiques({ s }: { s: StatistiquesAdmin }) {
  const cartes: [string, string, string?][] = [
    ["Revenu mensuel estimé", euros.format(s.revenu_mensuel_estime), "HT, formules payantes"],
    ["Entreprises", String(s.entreprises), `+${s.nouvelles_30j} en 30 jours`],
    ["Actives", String(s.entreprises_actives_30j), "un devis en 30 jours"],
    ["Utilisateurs", String(s.utilisateurs)],
    ["Devis", String(s.devis)],
    ["Factures", String(s.factures)],
  ];
  return (
    <section className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        {cartes.map(([titre, valeur, aide]) => (
          <div key={titre} className="rounded-2xl border border-bordure bg-white p-4">
            <p className="text-sm text-texte-doux">{titre}</p>
            <p className="text-2xl font-bold">{valeur}</p>
            {aide && <p className="text-xs text-texte-doux">{aide}</p>}
          </div>
        ))}
      </div>
      <p className="text-sm text-texte-doux">
        {FORMULES.map((f) => `${NOMS_FORMULE[f]} : ${s.par_formule[f] ?? 0}`).join(" · ")} · offertes : {s.offertes} · suspendues :{" "}
        {s.suspendues}
      </p>
    </section>
  );
}

function Comptes({ apresAction }: { apresAction: () => void }) {
  const [q, setQ] = useState("");
  const [liste, setListe] = useState<EntrepriseAdmin[] | null>(null);
  const [choix, setChoix] = useState<EntrepriseAdminDetail | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  const chercher = useCallback((texte: string) => {
    adminApi.entreprises(texte).then(setListe, (e) => setErreur(e instanceof Error ? e.message : "Erreur"));
  }, []);
  useEffect(() => chercher(""), [chercher]);

  function rechercher(e: FormEvent) {
    e.preventDefault();
    chercher(q);
  }

  async function ouvrir(id: string) {
    setErreur(null);
    try {
      setChoix(await adminApi.entreprise(id));
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur");
    }
  }

  function misAJour(d: EntrepriseAdminDetail) {
    setChoix(d);
    setListe((l) => l?.map((e) => (e.id === d.id ? d : e)) ?? null);
    apresAction();
  }

  return (
    <section className="flex flex-wrap items-start gap-5">
      <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-3">
        <form onSubmit={rechercher} className="flex gap-2" role="search">
          <label htmlFor="recherche" className="sr-only">
            Chercher une entreprise ou une adresse e-mail
          </label>
          <input
            id="recherche"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Nom de l'entreprise ou e-mail"
            className="min-h-12 flex-1 rounded-xl border border-bordure bg-white px-4"
          />
          <Bouton type="submit">Chercher</Bouton>
        </form>
        <Erreur message={erreur} />
        <div className="overflow-x-auto rounded-2xl border border-bordure bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-fond text-texte-doux">
              <tr>
                <th className="p-3">Entreprise</th>
                <th className="p-3">Formule</th>
                <th className="p-3 text-right">Devis</th>
                <th className="p-3 text-right">Factures</th>
                <th className="p-3">Dernière activité</th>
              </tr>
            </thead>
            <tbody>
              {liste?.map((e) => (
                <tr key={e.id} className={`border-t border-bordure ${choix?.id === e.id ? "bg-blue-50" : ""}`}>
                  <td className="p-3">
                    <button onClick={() => ouvrir(e.id)} className="text-left font-semibold text-primaire underline-offset-2 hover:underline">
                      {e.nom}
                    </button>
                    <span className="block text-xs text-texte-doux">
                      {e.metier} · inscrite le {jour(e.created_at)} · {e.utilisateurs} pers.
                    </span>
                  </td>
                  <td className="p-3">
                    <Formule f={e} />
                  </td>
                  <td className="p-3 text-right">{e.devis}</td>
                  <td className="p-3 text-right">{e.factures}</td>
                  <td className="p-3">{jour(e.derniere_activite)}</td>
                </tr>
              ))}
              {liste?.length === 0 && (
                <tr>
                  <td colSpan={5} className="p-4 text-texte-doux">
                    Aucune entreprise trouvée.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {choix && <Fiche key={`${choix.id}-${choix.formule}-${choix.formule_offerte}`} e={choix} onChange={misAJour} onFermer={() => setChoix(null)} />}
    </section>
  );
}

function Formule({ f }: { f: EntrepriseAdmin }) {
  return (
    <span className="flex flex-wrap gap-1">
      <span className="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-semibold text-primaire-fonce">{NOMS_FORMULE[f.formule]}</span>
      {f.formule_offerte && <span className="rounded-full bg-green-50 px-2 py-0.5 text-xs font-semibold text-green-800">Offerte</span>}
      {f.suspendue && <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-800">Suspendue</span>}
    </span>
  );
}

function Fiche({ e, onChange, onFermer }: { e: EntrepriseAdminDetail; onChange: (d: EntrepriseAdminDetail) => void; onFermer: () => void }) {
  const [formule, setFormule] = useState<CodeFormule>(e.formule);
  const [offerte, setOfferte] = useState(e.formule_offerte);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function agir(action: () => Promise<EntrepriseAdminDetail>) {
    setErreur(null);
    setChargement(true);
    try {
      onChange(await action());
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Erreur");
    } finally {
      setChargement(false);
    }
  }

  function suspendre() {
    const motif = window.prompt("Raison de la suspension (visible dans le journal) :");
    if (motif && motif.trim().length >= 3) void agir(() => adminApi.suspendre(e.id, motif.trim()));
  }

  function retirer2fa(id: string, email: string) {
    const motif = window.prompt(
      `Retirer la double authentification de ${email} ? Faites-le seulement après avoir vérifié son identité.\nComment l'avez-vous vérifiée ?`,
    );
    if (motif && motif.trim().length >= 3) void agir(() => adminApi.retirer2fa(id, motif.trim()));
  }

  return (
    <aside className="flex min-w-0 flex-[1_1_340px] flex-col gap-4 rounded-2xl border border-bordure bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">{e.nom}</h2>
          <p className="text-sm text-texte-doux">
            {[e.ville, e.siret && `SIRET ${e.siret}`].filter(Boolean).join(" · ") || "Coordonnées non renseignées"}
          </p>
        </div>
        <button onClick={onFermer} aria-label="Fermer la fiche" className="h-11 w-11 text-xl text-texte-doux">
          ×
        </button>
      </div>

      <dl className="grid grid-cols-3 gap-2 text-center text-sm">
        {[
          ["Devis", e.devis],
          ["En 30 j", e.devis_30j],
          ["Documents", e.documents],
        ].map(([t, v]) => (
          <div key={t} className="rounded-xl bg-fond p-2">
            <dt className="text-texte-doux">{t}</dt>
            <dd className="text-lg font-bold">{v}</dd>
          </div>
        ))}
      </dl>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 font-semibold">Formule</legend>
        <label htmlFor="formule" className="sr-only">
          Formule
        </label>
        <select
          id="formule"
          value={formule}
          onChange={(ev) => setFormule(ev.target.value as CodeFormule)}
          className="min-h-12 rounded-xl border border-bordure bg-white px-3"
        >
          {FORMULES.map((f) => (
            <option key={f} value={f}>
              {NOMS_FORMULE[f]}
            </option>
          ))}
        </select>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={offerte} onChange={(ev) => setOfferte(ev.target.checked)} className="h-5 w-5" />
          Offerte (gratuite, sans limite de durée)
        </label>
        <Bouton
          chargement={chargement}
          disabled={formule === e.formule && offerte === e.formule_offerte}
          onClick={() => agir(() => adminApi.formule(e.id, formule, offerte))}
        >
          Enregistrer la formule
        </Bouton>
      </fieldset>

      <div className="flex flex-col gap-2">
        <h3 className="font-semibold">Personnes</h3>
        {e.utilisateurs_liste.map((u) => (
          <div key={u.id} className="flex flex-col gap-2 rounded-xl border border-bordure p-3 text-sm">
            <span className="font-semibold break-all">{u.email}</span>
            <span className="text-texte-doux">
              {u.role} · 2FA {u.deux_facteurs ? "active" : "non"} · vu le {jour(u.derniere_connexion)} · {u.appareils_connectes} appareil(s)
            </span>
            <div className="flex flex-wrap gap-2">
              <Bouton variante="secondaire" className="min-h-11 text-sm" onClick={() => agir(() => adminApi.deconnecter(u.id))}>
                Déconnecter
              </Bouton>
              {u.deux_facteurs && (
                <Bouton variante="danger" className="min-h-11 text-sm" onClick={() => retirer2fa(u.id, u.email)}>
                  Retirer la 2FA
                </Bouton>
              )}
            </div>
          </div>
        ))}
      </div>

      <Erreur message={erreur} />
      {e.suspendue ? (
        <div className="flex flex-col gap-2">
          <p className="rounded-xl bg-red-50 p-3 text-sm text-red-900">
            Suspendue le {jour(e.suspendue_le)} : {e.suspension_motif}
          </p>
          <Bouton chargement={chargement} onClick={() => agir(() => adminApi.reactiver(e.id))}>
            Réactiver le compte
          </Bouton>
        </div>
      ) : (
        <Bouton variante="danger" chargement={chargement} onClick={suspendre}>
          Suspendre le compte
        </Bouton>
      )}
      <p className="text-xs text-texte-doux">
        Le contenu des clients (devis, factures, documents, dictées) reste privé : l&apos;administration n&apos;y donne pas accès.
      </p>
    </aside>
  );
}

function Journal() {
  const [lignes, setLignes] = useState<LigneJournal[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    adminApi.journal().then(setLignes, (e) => setErreur(e instanceof Error ? e.message : "Erreur"));
  }, []);
  return (
    <section className="flex flex-col gap-3">
      <Erreur message={erreur} />
      <div className="overflow-x-auto rounded-2xl border border-bordure bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-fond text-texte-doux">
            <tr>
              <th className="p-3">Date</th>
              <th className="p-3">Action</th>
              <th className="p-3">Entreprise</th>
              <th className="p-3">Détail</th>
              <th className="p-3">Par</th>
            </tr>
          </thead>
          <tbody>
            {lignes?.map((l, i) => (
              <tr key={i} className="border-t border-bordure">
                <td className="p-3 whitespace-nowrap">{new Date(l.created_at).toLocaleString("fr-FR")}</td>
                <td className="p-3">{ACTIONS[l.action] ?? l.action}</td>
                <td className="p-3">{l.entreprise ?? "—"}</td>
                <td className="p-3">{l.detail ?? ""}</td>
                <td className="p-3 break-all">{l.admin_email}</td>
              </tr>
            ))}
            {lignes?.length === 0 && (
              <tr>
                <td colSpan={5} className="p-4 text-texte-doux">
                  Aucune action pour l&apos;instant.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
