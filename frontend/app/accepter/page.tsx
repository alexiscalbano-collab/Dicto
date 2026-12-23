"use client";

// Page publique (sans compte) : le client lit le devis reçu par e-mail et l'accepte ou le refuse.
// Le lien secret arrive dans le # de l'adresse : il n'est jamais envoyé dans une URL au serveur.

import { useEffect, useState, type FormEvent } from "react";

import { ChoixLangue } from "@/components/ChoixLangue";
import { LiensLegaux } from "@/components/PageLegale";
import { Bouton, Carte, Champ, Erreur } from "@/components/ui";
import { acceptationApi, type DevisPublic } from "@/lib/api";
import { dateCourte, euros } from "@/lib/devis";
import { mentionFranchise } from "@/lib/legal";

function taux(t: number) {
  return `${String(t).replace(".", ",")} %`;
}

export default function Accepter() {
  const [jeton, setJeton] = useState("");
  const [devis, setDevis] = useState<DevisPublic | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);
  const [refus, setRefus] = useState(false);

  useEffect(() => {
    const valeur = new URLSearchParams(window.location.hash.slice(1)).get("jeton") ?? "";
    let actif = true;
    acceptationApi.lire(valeur).then(
      (d) => {
        if (!actif) return;
        setJeton(valeur);
        setDevis(d);
      },
      (e) => actif && setErreur(e instanceof Error ? e.message : "Ce lien n'est pas valable."),
    );
    return () => {
      actif = false;
    };
  }, []);

  async function agir(action: () => Promise<DevisPublic>) {
    setErreur(null);
    setChargement(true);
    try {
      setDevis(await action());
      setRefus(false);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  async function ouvrirPdf() {
    try {
      const url = URL.createObjectURL(await acceptationApi.pdf(jeton));
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "PDF indisponible.");
    }
  }

  function accepter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void agir(() => acceptationApi.accepter(jeton, String(f.get("nom"))));
  }

  function refuser(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void agir(() => acceptationApi.refuser(jeton, String(f.get("motif") ?? "")));
  }

  if (!devis) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-6 bg-white px-6 py-16">
        <h1 className="text-2xl font-bold">Devis</h1>
        {erreur ? <Erreur message={erreur} /> : <p className="text-texte-doux">Chargement…</p>}
      </main>
    );
  }

  return (
    <main className="relative mx-auto flex min-h-screen max-w-xl flex-col gap-6 bg-white px-6 py-10">
      <ChoixLangue className="self-end" />
      <div>
        <p className="text-texte-doux"><span translate="no">{devis.entreprise}</span></p>
        <h1 className="text-2xl font-bold">
          Devis n° {devis.numero} — <span translate="no">{devis.titre}</span>
        </h1>
        <p className="text-texte-doux">
          Pour <span translate="no">{devis.client}</span>
          {devis.adresse ? `, ${devis.adresse}` : ""}
        </p>
      </div>

      <Carte>
        <ul className="flex flex-col gap-2">
          {devis.lignes.map((l, i) => (
            <li key={i} className="flex justify-between gap-4">
              <span>
                <span translate="no">{l.libelle}</span>{" "}
                <span className="text-texte-doux">
                  ({String(l.quantite).replace(".", ",")} {l.unite} × {euros.format(l.prix_unitaire)})
                </span>
              </span>
              <span className="whitespace-nowrap">{euros.format(l.total_ht)}</span>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-col gap-1 border-t pt-3 text-right">
          <span>Total HT : {euros.format(devis.total_ht)}</span>
          {devis.franchise_tva ? (
            <span className="text-texte-doux">{mentionFranchise()}</span>
          ) : (
            devis.detail_tva.map((t) => (
              <span key={t.taux}>
                TVA {taux(t.taux)} : {euros.format(t.tva)}
              </span>
            ))
          )}
          <strong className="text-lg">Total TTC : {euros.format(devis.total_ttc)}</strong>
        </div>
      </Carte>

      {devis.delai && <p>Délai : {devis.delai}</p>}
      {devis.conditions_paiement && <p className="text-texte-doux">{devis.conditions_paiement}</p>}
      <Bouton variante="secondaire" onClick={ouvrirPdf}>
        Voir le devis complet (PDF)
      </Bouton>

      <Erreur message={erreur} />

      {devis.statut === "accepte" ? (
        <div className="rounded-lg bg-green-50 p-4 text-green-900" role="status">
          Devis accepté le {devis.signe_le ? dateCourte(devis.signe_le) : ""} par <span translate="no">{devis.signe_par}</span>. {devis.entreprise} a été
          prévenu.
        </div>
      ) : refus ? (
        <form onSubmit={refuser} className="flex flex-col gap-3">
          <Champ label="Un mot pour l'entreprise (facultatif)" name="motif" maxLength={500} />
          <div className="flex gap-3">
            <Bouton type="submit" variante="danger" chargement={chargement}>
              Confirmer le refus
            </Bouton>
            <Bouton type="button" variante="secondaire" onClick={() => setRefus(false)}>
              Retour
            </Bouton>
          </div>
        </form>
      ) : (
        <form onSubmit={accepter} className="flex flex-col gap-4">
          {devis.statut === "refuse" && (
            <p className="text-texte-doux" role="status">
              Vous avez refusé ce devis. Vous pouvez encore l&apos;accepter tant qu&apos;il est valable.
            </p>
          )}
          <p className="text-texte-doux">Valable jusqu&apos;au {dateCourte(devis.valable_jusqu_au)}.</p>
          <Champ label="Votre nom et prénom" name="nom" autoComplete="name" minLength={2} maxLength={120} required />
          <label className="flex items-start gap-3">
            <input type="checkbox" name="accepte" required className="mt-1 h-5 w-5" />
            <span>
              « {devis.mention_accord} ». J&apos;accepte ce devis de {euros.format(devis.total_ttc)} TTC et les conditions
              qui y figurent.
            </span>
          </label>
          {devis.clients_particuliers && (
            <p className="text-sm text-texte-doux">
              Si vous êtes un particulier, vous disposez d&apos;un délai de rétractation de 14 jours (formulaire dans le PDF).
            </p>
          )}
          <p className="text-sm text-texte-doux">
            Votre nom, la date, votre adresse IP et votre navigateur sont enregistrés comme preuve de l&apos;accord.
          </p>
          <div className="flex flex-wrap gap-3">
            <Bouton type="submit" chargement={chargement}>
              Accepter le devis
            </Bouton>
            {devis.statut !== "refuse" && (
              <Bouton type="button" variante="secondaire" onClick={() => setRefus(true)}>
                Refuser
              </Bouton>
            )}
          </div>
        </form>
      )}
      <LiensLegaux />
    </main>
  );
}
