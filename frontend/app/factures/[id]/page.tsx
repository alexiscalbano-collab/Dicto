"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Protege } from "@/components/Protege";
import { Bouton, Champ, Erreur } from "@/components/ui";
import { facturesApi, LANGUES, NOMS_FACTURE, STATUTS_FACTURE, type Facture } from "@/lib/api";
import { ecrireNombre, euros } from "@/lib/devis";
import { locale } from "@/lib/i18n/format";

const date = (iso: string) => new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "long", year: "numeric" });

export default function PageFacture() {
  const { id } = useParams<{ id: string }>();
  return (
    <Protege>
      {() => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <Fiche id={id} />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Fiche({ id }: { id: string }) {
  const [facture, setFacture] = useState<Facture | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  useEffect(() => {
    facturesApi.lire(id).then(setFacture, (e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
  }, [id]);

  async function marquer(payee: boolean) {
    setErreur(null);
    setChargement(true);
    try {
      setFacture(await facturesApi.paiement(id, payee));
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  if (!facture) return erreur ? <Erreur message={erreur} /> : <p role="status">Chargement…</p>;
  const s = STATUTS_FACTURE[facture.statut];

  return (
    <>
      <header className="flex items-center gap-1">
        <Link href="/factures" aria-label="Retour aux factures" className="-ml-3 flex h-11 w-11 items-center justify-center text-xl">
          ←
        </Link>
        <h1 className="flex-1 text-lg font-semibold">
          {facture.type === "acompte" ? "Facture d'acompte" : NOMS_FACTURE[facture.type]} {facture.numero}
        </h1>
        <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${s.style}`}>{s.libelle}</span>
      </header>

      <section className="flex flex-col gap-1 rounded-2xl border border-bordure bg-white p-4 text-sm">
        <p className="text-base font-semibold"><span translate="no">{facture.titre}</span></p>
        <p>
          <span translate="no">{facture.client}</span>
          {facture.client_siren ? ` · SIREN ${facture.client_siren}` : ""}
        </p>
        {facture.adresse && <p className="text-texte-doux">{facture.adresse}</p>}
        <p className="mt-2 text-texte-doux">
          Émise le {date(facture.date_emission)} · réalisé le {date(facture.date_execution)}
          {facture.devis_id && (
            <>
              {" · "}
              <Link href={`/devis/${facture.devis_id}`} className="text-primaire underline">
                devis {facture.devis_numero}
              </Link>
            </>
          )}
        </p>
        {facture.origine && (
          <p>
            Annule la facture{" "}
            <Link href={`/factures/${facture.origine.id}`} className="text-primaire underline">
              {facture.origine.numero}
            </Link>
            {facture.motif ? ` · ${facture.motif}` : ""}
          </p>
        )}
        {facture.annulee_par ? (
          <p className="font-semibold">
            Annulée par l&apos;avoir{" "}
            <Link href={`/factures/${facture.annulee_par.id}`} className="text-primaire underline">
              {facture.annulee_par.numero}
            </Link>
          </p>
        ) : (
          facture.type !== "avoir" && (
            <p className={facture.statut === "en_retard" ? "font-semibold text-red-700" : "text-texte-doux"}>
              {facture.statut === "payee" && facture.date_paiement
                ? `Payée le ${date(facture.date_paiement)}`
                : `${euros.format(facture.a_payer)} à régler avant le ${date(facture.date_echeance)}`}
            </p>
          )
        )}
      </section>

      <section className="rounded-2xl border border-bordure bg-white">
        <ul className="divide-y divide-bordure">
          {facture.lignes.map((l, i) => (
            <li key={i} className="flex justify-between gap-3 px-4 py-3 text-sm">
              <span>
                <span translate="no">{l.libelle}</span>
                <span className="block text-texte-doux">
                  {ecrireNombre(l.quantite)} {l.unite} × {euros.format(l.prix_unitaire)}
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{euros.format(l.total_ht)}</span>
            </li>
          ))}
        </ul>
        <dl className="flex flex-col gap-1 border-t border-bordure px-4 py-3 text-sm">
          <div className="flex justify-between">
            <dt>Total HT</dt>
            <dd className="tabular-nums">{euros.format(facture.total_ht)}</dd>
          </div>
          {facture.franchise_tva || facture.detail_tva.length === 1 ? (
            <div className="flex justify-between">
              <dt>{facture.franchise_tva ? "TVA non applicable" : `TVA ${ecrireNombre(facture.detail_tva[0].taux)} %`}</dt>
              <dd className="tabular-nums">{euros.format(facture.total_tva)}</dd>
            </div>
          ) : (
            facture.detail_tva.map((d) => (
              <div key={d.taux} className="flex justify-between">
                <dt>
                  TVA {ecrireNombre(d.taux)} % sur {euros.format(d.base_ht)}
                </dt>
                <dd className="tabular-nums">{euros.format(d.tva)}</dd>
              </div>
            ))
          )}
          <div className="flex justify-between text-base font-bold">
            <dt>Total TTC</dt>
            <dd className="tabular-nums">{euros.format(facture.total_ttc)}</dd>
          </div>
          {facture.acomptes_deduits.map((a) => (
            <div key={a.numero} className="flex justify-between">
              <dt>Acompte {a.numero}</dt>
              <dd className="tabular-nums">{euros.format(-a.ttc)}</dd>
            </div>
          ))}
          {facture.acomptes_deduits.length > 0 && (
            <div className="flex justify-between text-base font-bold">
              <dt>Reste à payer</dt>
              <dd className="tabular-nums">{euros.format(facture.a_payer)}</dd>
            </div>
          )}
        </dl>
      </section>

      <Erreur message={erreur} />
      <a
        href={facturesApi.urlPdf(facture.id)}
        target="_blank"
        rel="noopener"
        className="flex min-h-12 items-center justify-center rounded-xl border border-slate-300 bg-white font-semibold hover:bg-slate-50"
      >
        Voir le PDF
      </a>
      {facture.electronique ? (
        <p className="text-sm text-texte-doux">
          <strong className="text-green-800">Facture électronique</strong> : le PDF contient les données Factur-X, lisibles
          par les logiciels comptables.
        </p>
      ) : (
        <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          <strong>PDF simple, sans Factur-X</strong> : il manquait votre n° de TVA intracommunautaire à l&apos;émission.
          Ajoutez-le dans{" "}
          <Link href="/entreprise" className="font-semibold underline">Mon entreprise</Link> pour que vos prochaines
          factures soient électroniques.
        </p>
      )}
      {facture.langue !== "fr" && (
        <p className="text-sm text-texte-doux">
          PDF bilingue : français et {LANGUES.find((l) => l.code === facture.langue)?.nom.split(" (")[0].toLowerCase() ?? facture.langue}.
        </p>
      )}
      {facture.type !== "avoir" && !facture.annulee_par && (
        facture.statut === "payee" ? (
          <Bouton variante="secondaire" chargement={chargement} onClick={() => marquer(false)}>
            Annuler « payée »
          </Bouton>
        ) : (
          <Bouton chargement={chargement} onClick={() => marquer(true)}>
            Marquer comme payée
          </Bouton>
        )
      )}
      <Envoi facture={facture} apresEnvoi={setFacture} />
      {facture.type !== "avoir" && !facture.annulee_par && <Avoir facture={facture} />}
      <p className="text-xs text-texte-doux">
        Une facture émise ne se modifie pas et ne se supprime pas. En cas d&apos;erreur, on l&apos;annule par un avoir, puis on
        refait la facture depuis le devis.
      </p>
    </>
  );
}

function Envoi({ facture, apresEnvoi }: { facture: Facture; apresEnvoi: (f: Facture) => void }) {
  const [ouvert, setOuvert] = useState(false);
  const [email, setEmail] = useState(facture.client_email ?? "");
  const [message, setMessage] = useState("");
  const [copie, setCopie] = useState(true);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  const [relance, setRelance] = useState(false);
  const [erreurRelance, setErreurRelance] = useState<string | null>(null);
  async function relancer() {
    setErreurRelance(null);
    setRelance(true);
    try {
      apresEnvoi(await facturesApi.relancer(facture.id));
    } catch (err) {
      setErreurRelance(err instanceof Error ? err.message : "La relance a échoué.");
    } finally {
      setRelance(false);
    }
  }

  async function envoyer(e: React.FormEvent) {
    e.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      apresEnvoi(await facturesApi.envoyer(facture.id, { email: email.trim(), message, copie }));
      setOuvert(false);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "L'envoi a échoué.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      {facture.envoye_le && (
        <p className="text-sm text-texte-doux">
          Envoyée à {facture.envoye_a} le {date(facture.envoye_le)}.
        </p>
      )}
      {facture.relances > 0 && facture.relance_le && (
        <p className="text-sm text-texte-doux">
          Relancée {facture.relances} fois, la dernière le {date(facture.relance_le)}.
        </p>
      )}
      <Erreur message={erreurRelance} />
      {facture.envoye_le && facture.type !== "avoir" && !facture.annulee_par && facture.statut !== "payee" && (
        <Bouton variante="secondaire" chargement={relance} onClick={relancer}>
          Relancer le client maintenant
        </Bouton>
      )}
      {!ouvert ? (
        <Bouton variante="secondaire" onClick={() => setOuvert(true)}>
          {facture.envoye_le ? "Renvoyer au client" : "Envoyer au client"}
        </Bouton>
      ) : (
        <form onSubmit={envoyer} className="flex flex-col gap-3">
          <Champ label="E-mail du client" id="facture-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} maxLength={254} />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="facture-message" className="text-sm font-semibold">
              Message (facultatif)
            </label>
            <textarea
              id="facture-message"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={4}
              maxLength={3000}
              placeholder="Laissez vide pour un message standard avec le montant et l'échéance."
              className="rounded-xl border border-slate-300 bg-white p-3 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
            />
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={copie} onChange={(e) => setCopie(e.target.checked)} className="h-5 w-5" />
            M&apos;envoyer une copie
          </label>
          <Erreur message={erreur} />
          <div className="flex gap-2">
            <Bouton type="button" variante="secondaire" onClick={() => setOuvert(false)} className="flex-1">
              Annuler
            </Bouton>
            <Bouton type="submit" chargement={envoi} className="flex-1">
              Envoyer le PDF
            </Bouton>
          </div>
        </form>
      )}
    </section>
  );
}

function Avoir({ facture }: { facture: Facture }) {
  const router = useRouter();
  const [ouvert, setOuvert] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);

  async function creer(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const motif = String(new FormData(e.currentTarget).get("motif")).trim();
    setErreur(null);
    setChargement(true);
    try {
      const avoir = await facturesApi.avoir(facture.id, motif);
      router.push(`/factures/${avoir.id}`);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Erreur inconnue");
      setChargement(false);
    }
  }

  if (!ouvert)
    return (
      <button type="button" onClick={() => setOuvert(true)} className="min-h-11 self-center text-sm font-semibold text-red-700 underline">
        Annuler par un avoir
      </button>
    );
  return (
    <form onSubmit={creer} className="flex flex-col gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
      <p className="text-sm">
        L&apos;avoir annule toute la facture {facture.numero} ({euros.format(facture.total_ttc)}). Elle restera visible, marquée
        « Annulée ».
      </p>
      <Champ label="Motif" name="motif" required minLength={3} maxLength={300} placeholder="Ex. : erreur sur le montant" />
      <Erreur message={erreur} />
      <div className="flex gap-2">
        <Bouton type="button" variante="secondaire" onClick={() => setOuvert(false)} className="flex-1">
          Retour
        </Bouton>
        <Bouton type="submit" chargement={chargement} className="flex-1">
          Créer l&apos;avoir
        </Bouton>
      </div>
    </form>
  );
}
