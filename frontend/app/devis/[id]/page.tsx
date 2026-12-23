"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { PassageSurligne } from "@/components/PassageSurligne";
import { ComparaisonPrixFournisseurs } from "@/components/PrixFournisseurs";
import { Protege } from "@/components/Protege";
import { Bouton, Champ, Erreur } from "@/components/ui";
import {
  devisApi,
  facturesApi,
  LANGUES,
  NOMS_FACTURE,
  STATUTS_FACTURE,
  type DevisEnregistre,
  type FacturesDuDevis,
  type Langue,
  type LigneEnregistree,
  type StatutDevis,
  type StatutLigne,
} from "@/lib/api";
import {
  BADGES_LIGNE,
  COMPTES_DANS_LE_TOTAL,
  TAUX_TVA,
  STATUTS_DEVIS,
  calculerTotaux,
  ecrireNombre,
  euros,
  lireNombre,
  totalLigneCentimes,
} from "@/lib/devis";
import { metier, type ProfilMetier } from "@/lib/metiers";
import { mentionFranchise } from "@/lib/legal";
import { locale } from "@/lib/i18n/format";

const OPTIONS_TVA = (batiment: boolean) => [
  { valeur: 20, label: "20 % (taux normal)" },
  { valeur: 10, label: batiment ? "10 % (travaux, logement de plus de 2 ans)" : "10 % (taux intermédiaire)" },
  { valeur: 5.5, label: batiment ? "5,5 % (rénovation énergétique)" : "5,5 % (taux réduit)" },
  { valeur: 2.1, label: "2,1 % (taux particulier)" },
  { valeur: 0, label: "0 % (exonération)" },
];

/** Ligne en cours de saisie : quantité et prix gardés en texte pour pouvoir taper « 42, » sans être corrigé. */
type LigneEdition = {
  cle: string;
  libelle: string;
  quantite: string;
  unite: string;
  prix: string;
  taux: number | null; // vide = taux du devis
  statut: StatutLigne;
  remarque: string | null;
  source: LigneEnregistree["source"];
};

type Edition = {
  titre: string;
  client: string;
  adresse: string;
  client_email: string;
  delai: string;
  taux_tva: number;
  mention_exoneration: string;
  langue: Langue;
  statut: StatutDevis;
  lignes: LigneEdition[];
  suggestions: { libelle: string; raison: string }[];
};

let compteur = 0;
const nouvelleCle = () => `l${Date.now()}-${compteur++}`;

function versEdition(d: DevisEnregistre): Edition {
  return {
    titre: d.titre,
    client: d.client,
    adresse: d.adresse,
    client_email: d.client_email ?? "",
    delai: d.delai,
    taux_tva: d.taux_tva,
    mention_exoneration: d.mention_exoneration,
    langue: d.langue,
    statut: d.statut,
    suggestions: d.suggestions,
    lignes: d.lignes.map((l) => ({
      cle: l.id,
      libelle: l.libelle,
      quantite: ecrireNombre(l.quantite),
      unite: l.unite,
      prix: ecrireNombre(l.prix_unitaire),
      taux: l.taux_tva,
      statut: l.statut,
      remarque: l.remarque,
      source: l.source,
    })),
  };
}

export default function PageDevis() {
  const { id } = useParams<{ id: string }>();
  return (
    <Protege>
      {(moi) => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-44">
            <Editeur id={id} profil={metier(moi.metier)} />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Editeur({ id, profil }: { id: string; profil: ProfilMetier }) {
  const router = useRouter();
  const [devis, setDevis] = useState<DevisEnregistre | null>(null);
  const [edition, setEdition] = useState<Edition | null>(null);
  const [reference, setReference] = useState(""); // dernier état enregistré, pour savoir s'il y a des changements
  const [erreur, setErreur] = useState<string | null>(null);
  const [enregistrement, setEnregistrement] = useState(false);
  const [traduction, setTraduction] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [introuvable, setIntrouvable] = useState(false);

  useEffect(() => {
    devisApi.lire(id).then(
      (d) => {
        const e = versEdition(d);
        setDevis(d);
        setEdition(e);
        setReference(JSON.stringify(e));
      },
      () => setIntrouvable(true),
    );
  }, [id]);

  const modifie = edition !== null && JSON.stringify(edition) !== reference;

  // Prévenir avant de quitter la page avec des changements non enregistrés
  useEffect(() => {
    if (!modifie) return;
    const avertir = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", avertir);
    return () => window.removeEventListener("beforeunload", avertir);
  }, [modifie]);

  const totaux = useMemo(
    () =>
      edition
        ? calculerTotaux(
            edition.lignes.map((l) => ({ quantite: lireNombre(l.quantite), prix: lireNombre(l.prix), statut: l.statut, taux: l.taux })),
            edition.taux_tva,
            Boolean(devis?.franchise_tva),
          )
        : null,
    [edition, devis?.franchise_tva],
  );

  if (introuvable)
    return (
      <div className="flex flex-col gap-3">
        <p className="rounded-2xl border border-bordure bg-white p-4">Ce devis n&apos;existe pas ou a été supprimé.</p>
        <Link href="/devis" className="font-semibold text-primaire underline">
          Retour à mes devis
        </Link>
      </div>
    );
  if (!devis || !edition || !totaux) return <p role="status">Chargement…</p>;

  const changer = (champs: Partial<Edition>) => {
    setMessage(null);
    setEdition({ ...edition, ...champs });
  };
  const changerLigne = (cle: string, champs: Partial<LigneEdition>) =>
    changer({ lignes: edition.lignes.map((l) => (l.cle === cle ? { ...l, ...champs } : l)) });

  function ajouterLigne(libelle = "") {
    const cle = nouvelleCle();
    changer({
      lignes: [...edition!.lignes, { cle, libelle, quantite: "1", unite: "u", prix: "0", taux: null, statut: "a_completer", remarque: null, source: null }],
      suggestions: edition!.suggestions.filter((s) => s.libelle !== libelle),
    });
    setTimeout(() => document.getElementById(`libelle-${cle}`)?.focus(), 50);
  }

  function deplacer(index: number, sens: -1 | 1) {
    const lignes = [...edition!.lignes];
    const cible = index + sens;
    if (cible < 0 || cible >= lignes.length) return;
    [lignes[index], lignes[cible]] = [lignes[cible], lignes[index]];
    changer({ lignes });
  }

  async function enregistrer() {
    setErreur(null);
    setMessage(null);
    const lignes = [];
    for (const [i, l] of edition!.lignes.entries()) {
      const quantite = lireNombre(l.quantite);
      const prix = lireNombre(l.prix);
      if (!l.libelle.trim()) return setErreur(`Ligne ${i + 1} : la désignation est vide.`);
      if (!(quantite > 0)) return setErreur(`Ligne ${i + 1} : quantité invalide (« ${l.quantite} »).`);
      if (!(prix >= 0)) return setErreur(`Ligne ${i + 1} : prix invalide (« ${l.prix} »).`);
      lignes.push({
        libelle: l.libelle.trim(),
        quantite,
        unite: l.unite.trim() || "u",
        prix_unitaire: prix,
        taux_tva: l.taux,
        statut: l.statut,
        remarque: l.remarque,
        source: l.source,
      });
    }
    setEnregistrement(true);
    try {
      const d = await devisApi.modifier(id, { ...edition!, client_email: edition!.client_email.trim() || null, lignes });
      const e = versEdition(d);
      setDevis(d);
      setEdition(e);
      setReference(JSON.stringify(e));
      setMessage("Devis enregistré.");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "L'enregistrement a échoué.");
    } finally {
      setEnregistrement(false);
    }
  }

  async function retraduire() {
    setErreur(null);
    setTraduction(true);
    try {
      const d = await devisApi.traduire(id);
      setDevis(d);
      setMessage(d.traduction_complete ? "Traduction terminée." : null);
      if (!d.traduction_complete) setErreur("L'IA ne répond toujours pas. Réessayez dans un moment.");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "La traduction a échoué.");
    } finally {
      setTraduction(false);
    }
  }

  async function supprimer() {
    if (!window.confirm(`Supprimer définitivement le devis ${devis!.numero} ?`)) return;
    try {
      await devisApi.supprimer(id);
      setReference(JSON.stringify(edition)); // plus d'avertissement en partant
      router.push("/devis");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "La suppression a échoué.");
    }
  }

  return (
    <>
      <header className="flex items-center gap-3">
        <Link
          href="/devis"
          aria-label="Retour à mes devis"
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-bordure bg-white text-xl"
        >
          ‹
        </Link>
        <div className="min-w-0 flex-1">
          <p className="text-sm text-texte-doux">Devis {devis.numero}</p>
          <h1 className="truncate text-xl font-bold">{edition.titre || "Devis"}</h1>
        </div>
        <label className="sr-only" htmlFor="statut">
          Statut du devis
        </label>
        <select
          id="statut"
          value={edition.statut}
          onChange={(e) => changer({ statut: e.target.value as StatutDevis })}
          className={`min-h-11 rounded-lg border-0 px-2 text-sm font-semibold ${STATUTS_DEVIS.find((s) => s.valeur === edition.statut)?.style}`}
        >
          {STATUTS_DEVIS.map((s) => (
            <option key={s.valeur} value={s.valeur}>
              {s.label}
            </option>
          ))}
        </select>
      </header>

      <section className="flex flex-col gap-4 rounded-2xl border border-bordure bg-white p-4">
        <Champ label="Titre du devis" id="titre" value={edition.titre} onChange={(e) => changer({ titre: e.target.value })} maxLength={120} />
        <Champ label="Client" id="client" value={edition.client} onChange={(e) => changer({ client: e.target.value })} maxLength={120} placeholder="Ex. : M. Martin" />
        <Champ label={profil.lieu} id="adresse" value={edition.adresse} onChange={(e) => changer({ adresse: e.target.value })} maxLength={200} placeholder={profil.lieuExemple} />
        <Champ label="E-mail du client" id="client_email" type="email" value={edition.client_email} onChange={(e) => changer({ client_email: e.target.value })} maxLength={254} placeholder="Pour lui envoyer le devis" />
        <Champ label={profil.delai} id="delai" value={edition.delai} onChange={(e) => changer({ delai: e.target.value })} maxLength={200} placeholder={profil.delaiExemple} />
        <div className="flex flex-col gap-1">
          <label htmlFor="langue" className="text-sm font-medium">
            Langue du client
          </label>
          <select
            id="langue"
            value={edition.langue}
            onChange={(e) => changer({ langue: e.target.value as Langue })}
            className="min-h-11 rounded-lg border border-bordure bg-white px-3"
            aria-describedby="aide-langue"
          >
            {LANGUES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.nom}
              </option>
            ))}
          </select>
          <p id="aide-langue" className="text-xs text-texte-doux">
            {edition.langue === "fr"
              ? "Pour un client qui ne parle pas français : le devis et la facture restent en français, comme la loi l'exige, avec la traduction en dessous."
              : "Devis, facture et e-mail en français avec la traduction en dessous. Vos lignes sont traduites à l'enregistrement."}
          </p>
        </div>
      </section>

      {devis.langue !== "fr" && !devis.traduction_complete && reference === JSON.stringify(edition) && (
        <div role="status" className="flex flex-col gap-2 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p>
            <strong>Traduction incomplète</strong> : l&apos;IA n&apos;a pas répondu. Les textes non traduits restent en français
            seul sur le PDF (il reste valable).
          </p>
          <button
            type="button"
            onClick={retraduire}
            disabled={traduction}
            className="min-h-11 self-start rounded-lg border border-amber-300 bg-white px-4 font-semibold disabled:opacity-60"
          >
            {traduction ? "Traduction…" : "Réessayer la traduction"}
          </button>
        </div>
      )}

      {totaux.aRevoir > 0 && (
        <p role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>{totaux.aRevoir === 1 ? "1 ligne à revoir" : `${totaux.aRevoir} lignes à revoir`}</strong> : validez-les ou
          saisissez leur prix. Elles ne comptent pas dans le total tant qu&apos;elles ne sont pas validées.
        </p>
      )}

      <section aria-labelledby="titre-lignes" className="flex flex-col gap-3">
        <h2 id="titre-lignes" className="font-semibold">
          Lignes du devis
        </h2>
        {edition.lignes.length === 0 && <p className="text-sm text-texte-doux">Aucune ligne. Ajoutez-en une ci-dessous.</p>}
        <ol className="flex flex-col gap-3">
          {edition.lignes.map((l, i) => (
            <LigneEditable
              key={l.cle}
              ligne={l}
              numero={i + 1}
              premier={i === 0}
              dernier={i === edition.lignes.length - 1}
              changer={(champs) => changerLigne(l.cle, champs)}
              tauxDevis={edition.taux_tva}
              franchise={devis.franchise_tva}
              supprimer={() => changer({ lignes: edition.lignes.filter((x) => x.cle !== l.cle) })}
              deplacer={(sens) => deplacer(i, sens)}
            />
          ))}
        </ol>
        <Bouton variante="secondaire" onClick={() => ajouterLigne()}>
          + Ajouter une ligne
        </Bouton>
      </section>

      {edition.suggestions.length > 0 && (
        <section className="flex flex-col gap-2 rounded-2xl border border-bordure bg-white p-4">
          <h2 className="font-semibold">Souvent dans vos devis, pas dans celui-ci</h2>
          <ul className="flex flex-col gap-2">
            {edition.suggestions.map((s) => (
              <li key={s.libelle} className="flex items-center justify-between gap-3">
                <span className="text-sm">
                  <span className="font-semibold"><span translate="no">{s.libelle}</span></span>
                  {s.raison && <span className="block text-texte-doux"><span translate="no">{s.raison}</span></span>}
                </span>
                <button
                  onClick={() => ajouterLigne(s.libelle)}
                  className="min-h-11 shrink-0 rounded-lg border border-slate-300 px-3 text-sm font-semibold hover:bg-slate-50"
                >
                  + Ajouter
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
        {devis.franchise_tva ? (
          <p className="text-sm">
            <strong>{mentionFranchise()}</strong> : réglé dans{" "}
            <Link href="/entreprise" className="font-semibold text-primaire underline">
              Mon entreprise
            </Link>
            .
          </p>
        ) : (
        <>
        <label htmlFor="tva" className="text-sm font-semibold">
          TVA des lignes (sauf taux choisi sur une ligne)
        </label>
        <select
          id="tva"
          value={edition.taux_tva}
          onChange={(e) => changer({ taux_tva: Number(e.target.value) })}
          className="min-h-12 rounded-xl border border-slate-300 bg-white px-3"
        >
          {OPTIONS_TVA(profil.batiment).map((t) => (
            <option key={t.valeur} value={t.valeur}>
              {t.label}
            </option>
          ))}
        </select>
        </>
        )}
        <dl className="flex flex-col gap-1.5 text-sm">
          <div className="flex justify-between">
            <dt className="text-texte-doux">Total HT</dt>
            <dd className="font-semibold tabular-nums">{euros.format(totaux.ht)}</dd>
          </div>
          {devis.franchise_tva || totaux.detail.length === 1 ? (
            <div className="flex justify-between">
              <dt className="text-texte-doux">{devis.franchise_tva ? "TVA" : `TVA ${ecrireNombre(totaux.detail[0].taux)} %`}</dt>
              <dd className="tabular-nums">{euros.format(totaux.tva)}</dd>
            </div>
          ) : (
            totaux.detail.map((d) => (
              <div key={d.taux} className="flex justify-between">
                <dt className="text-texte-doux">
                  TVA {ecrireNombre(d.taux)} % sur {euros.format(d.base_ht)}
                </dt>
                <dd className="tabular-nums">{euros.format(d.tva)}</dd>
              </div>
            ))
          )}
          <div className="mt-1 flex justify-between border-t border-bordure pt-2.5 text-base">
            <dt className="font-semibold">Total TTC</dt>
            <dd className="font-bold tabular-nums">{euros.format(totaux.ttc)}</dd>
          </div>
        </dl>
        {!devis.franchise_tva && totaux.detail.some((d) => d.taux === 0) && (
          <Champ
            label="Mention d'exonération de TVA"
            id="mention_exoneration"
            value={edition.mention_exoneration}
            onChange={(e) => changer({ mention_exoneration: e.target.value })}
            maxLength={200}
            placeholder="Ex. : Exonération de TVA, article 261-4-4° du CGI"
            aide="Obligatoire quand une ligne est à 0 % : l'article de loi qui justifie l'exonération."
          />
        )}
        {totaux.aVerifier > 0 && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            + {euros.format(totaux.aVerifier)} HT de lignes à vérifier, <strong>non comptées</strong>.
          </p>
        )}
      </section>

      <ComparaisonPrixFournisseurs devis={devis} modifie={modifie} apresReprise={(d) => {
        const e = versEdition(d);
        setDevis(d);
        setEdition(e);
        setReference(JSON.stringify(e));
        setMessage("Prix fournisseur repris dans le devis.");
      }} />

      <PdfEtEnvoi devis={devis} modifie={modifie} apresEnvoi={(d) => {
        const e = versEdition(d);
        setDevis(d);
        setEdition(e);
        setReference(JSON.stringify(e));
      }} />

      <Facturation devis={devis} modifie={modifie} profil={profil} />

      {devis.dictee && (
        <details className="rounded-2xl border border-bordure bg-white p-4 text-sm">
          <summary className="cursor-pointer font-semibold">Ce que vous avez dicté</summary>
          <p className="mt-2 whitespace-pre-line text-texte-doux"><span translate="no">{devis.dictee}</span></p>
        </details>
      )}

      <button onClick={supprimer} className="min-h-11 self-center text-sm font-semibold text-red-700 underline">
        Supprimer ce devis
      </button>

      {/* Barre d'enregistrement, au-dessus de la navigation */}
      <div className="fixed inset-x-0 bottom-[4.5rem] z-10 border-t border-bordure bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-md flex-col gap-1.5 px-5 py-3">
          <Erreur message={erreur} />
          <div className="flex items-center gap-3">
            <p role="status" className="flex-1 text-sm text-texte-doux">
              {modifie ? "Modifications non enregistrées" : (message ?? "Tout est enregistré")}
            </p>
            <Bouton onClick={enregistrer} chargement={enregistrement} disabled={!modifie} className="min-h-12 px-6">
              Enregistrer
            </Bouton>
          </div>
        </div>
      </div>
    </>
  );
}

function LigneEditable({
  ligne: l,
  numero,
  premier,
  dernier,
  changer,
  supprimer,
  deplacer,
  tauxDevis,
  franchise,
}: {
  ligne: LigneEdition;
  numero: number;
  premier: boolean;
  dernier: boolean;
  changer: (champs: Partial<LigneEdition>) => void;
  supprimer: () => void;
  deplacer: (sens: -1 | 1) => void;
  tauxDevis: number;
  franchise: boolean;
}) {
  const [sourceOuverte, setSourceOuverte] = useState(false);
  const quantite = lireNombre(l.quantite);
  const prix = lireNombre(l.prix);
  const badge = BADGES_LIGNE[l.statut];
  const total = totalLigneCentimes(quantite, prix) / 100;
  const prixRef = useRef(l.prix);

  // Saisir ou corriger un prix : c'est l'utilisateur qui en répond désormais
  function changerPrix(texte: string) {
    const valeur = lireNombre(texte);
    const statut: StatutLigne =
      valeur === 0 ? "a_completer" : l.statut === "ok" && texte === prixRef.current ? "ok" : "valide";
    changer({ prix: texte, statut, remarque: statut === "valide" ? null : l.remarque });
  }

  const champ = "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200";

  return (
    <li className="flex flex-col gap-2.5 rounded-2xl border border-bordure bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${badge.style}`}>{badge.texte}</span>
        <span className="flex items-center gap-1">
          <button onClick={() => deplacer(-1)} disabled={premier} aria-label={`Monter la ligne ${numero}`} className="h-9 w-9 rounded-lg text-texte-doux hover:bg-slate-100 disabled:opacity-30">
            ↑
          </button>
          <button onClick={() => deplacer(1)} disabled={dernier} aria-label={`Descendre la ligne ${numero}`} className="h-9 w-9 rounded-lg text-texte-doux hover:bg-slate-100 disabled:opacity-30">
            ↓
          </button>
          <button onClick={supprimer} aria-label={`Supprimer la ligne ${numero}`} className="h-9 w-9 rounded-lg text-red-700 hover:bg-red-50">
            ✕
          </button>
        </span>
      </div>

      <label className="sr-only" htmlFor={`libelle-${l.cle}`}>
        Désignation de la ligne {numero}
      </label>
      <textarea
        id={`libelle-${l.cle}`}
        value={l.libelle}
        onChange={(e) => changer({ libelle: e.target.value })}
        rows={2}
        maxLength={200}
        placeholder="Désignation (ex. : Pose paroi vitrée)"
        className="resize-none rounded-lg border border-slate-300 p-2.5 text-base font-semibold outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
      />

      <div className="grid grid-cols-[1fr_1fr_1.4fr] gap-2">
        <label className="flex flex-col gap-1 text-xs font-semibold text-texte-doux">
          Quantité
          <input
            inputMode="decimal"
            value={l.quantite}
            onChange={(e) =>
              changer({
                quantite: e.target.value,
                // une quantité douteuse corrigée par l'utilisateur devient la sienne
                ...(l.statut === "a_verifier" && l.remarque?.startsWith("Quantité") ? { statut: "valide" as const, remarque: null } : {}),
              })
            }
            aria-invalid={!(quantite > 0)}
            className={`${champ} ${quantite > 0 ? "" : "border-red-500"}`}
          />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-texte-doux">
          Unité
          <input value={l.unite} onChange={(e) => changer({ unite: e.target.value })} maxLength={12} className={champ} />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-texte-doux">
          Prix unitaire HT (€)
          <input
            inputMode="decimal"
            value={l.prix}
            onChange={(e) => changerPrix(e.target.value)}
            aria-invalid={!(prix >= 0)}
            className={`${champ} ${prix >= 0 ? "" : "border-red-500"}`}
          />
        </label>
      </div>

      {!franchise && (
        <label className="flex items-center gap-2 text-xs font-semibold text-texte-doux">
          TVA
          <select
            value={l.taux === null ? "" : String(l.taux)}
            onChange={(e) => changer({ taux: e.target.value === "" ? null : Number(e.target.value) })}
            className="min-h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm font-normal text-encre"
          >
            <option value="">Comme le devis ({ecrireNombre(tauxDevis)} %)</option>
            {TAUX_TVA.filter((t) => t !== tauxDevis).map((t) => (
              <option key={t} value={t}>
                {ecrireNombre(t)} %
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="flex items-center justify-between gap-2 text-sm">
        <span className="text-texte-doux">{l.remarque}</span>
        {COMPTES_DANS_LE_TOTAL.includes(l.statut) ? (
          <span className="shrink-0 font-semibold tabular-nums">{euros.format(total)}</span>
        ) : (
          <span className="shrink-0 text-right tabular-nums text-texte-doux">
            {euros.format(total)}
            <span className="block text-xs">non compté</span>
          </span>
        )}
      </div>

      {l.statut === "a_verifier" && (
        <Bouton variante="secondaire" onClick={() => changer({ statut: "valide", remarque: null })} className="min-h-11">
          ✓ Valider cette ligne
        </Bouton>
      )}

      {l.source && (
        <>
          <button onClick={() => setSourceOuverte(!sourceOuverte)} aria-expanded={sourceOuverte} className="self-start text-left text-sm font-semibold text-primaire underline">
            {sourceOuverte ? "Masquer la source" : `Source : ${l.source.nom}`}
          </button>
          {sourceOuverte && <PassageSurligne contenu={l.source.extrait} question={`${l.libelle} ${l.prix}`} />}
        </>
      )}
    </li>
  );
}

function PdfEtEnvoi({ devis, modifie, apresEnvoi }: { devis: DevisEnregistre; modifie: boolean; apresEnvoi: (d: DevisEnregistre) => void }) {
  const [ouvert, setOuvert] = useState(false);
  const [email, setEmail] = useState(devis.client_email ?? "");
  const [message, setMessage] = useState("");
  const [copie, setCopie] = useState(true);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [succes, setSucces] = useState<string | null>(null);
  const pret = devis.a_completer_avant_envoi.length === 0;

  // Le devis a été rechargé avec un autre e-mail client : on reprend le nouveau
  const [emailDuDevis, setEmailDuDevis] = useState(devis.client_email);
  if (emailDuDevis !== devis.client_email) {
    setEmailDuDevis(devis.client_email);
    setEmail(devis.client_email ?? "");
  }

  const [copieLien, setCopieLien] = useState(false);
  async function copierLien() {
    setErreur(null);
    setSucces(null);
    setCopieLien(true);
    try {
      const { url } = await devisApi.lien(devis.id);
      try {
        await navigator.clipboard.writeText(url);
        setSucces("Lien copié. Collez-le dans un SMS ou un message au client.");
      } catch {
        window.prompt("Copiez ce lien pour le client :", url);
      }
      apresEnvoi(await devisApi.lire(devis.id));
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Lien impossible.");
    } finally {
      setCopieLien(false);
    }
  }

  async function envoyer(e: React.FormEvent) {
    e.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      const d = await devisApi.envoyer(devis.id, { email: email.trim(), message, copie });
      apresEnvoi(d);
      setOuvert(false);
      setMessage("");
      setSucces(`Devis envoyé à ${d.envoye_a}.`);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "L'envoi a échoué.");
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <section aria-labelledby="titre-envoi" className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <h2 id="titre-envoi" className="font-semibold">
        PDF et envoi au client
      </h2>

      {!pret && (
        <div className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-semibold">À compléter avant l&apos;envoi :</p>
          <ul className="ml-4 list-disc">
            {devis.a_completer_avant_envoi.map((m) => (
              <li key={m}>
                {m.startsWith("Mon entreprise") ? (
                  <Link href="/entreprise" className="underline">
                    {m}
                  </Link>
                ) : (
                  m
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {modifie && <p className="text-sm text-texte-doux">Enregistrez vos modifications pour qu&apos;elles apparaissent dans le PDF.</p>}
      {devis.envoye_le && !succes && (
        <p className="text-sm text-texte-doux">
          Envoyé à {devis.envoye_a} le {new Date(devis.envoye_le).toLocaleDateString(locale(), { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}.
          {devis.relance_le && ` Relancé le ${new Date(devis.relance_le).toLocaleDateString(locale(), { day: "numeric", month: "long" })}.`}
        </p>
      )}
      {succes && (
        <p role="status" className="rounded-xl bg-green-50 p-3 text-sm font-semibold text-green-900">
          {succes}
        </p>
      )}
      {!ouvert && <Erreur message={erreur} />}
      {devis.signe_le && (
        <p role="status" className="rounded-xl bg-green-50 p-3 text-sm text-green-900">
          <strong>Accepté en ligne</strong> par {devis.signe_par} le{" "}
          {new Date(devis.signe_le).toLocaleDateString(locale(), { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" })}.
          Le devis ne se modifie plus.
        </p>
      )}
      {devis.refuse_le && !devis.signe_le && (
        <p className="rounded-xl bg-red-50 p-3 text-sm text-red-900">
          Refusé en ligne par le client{devis.refus_motif ? ` : « ${devis.refus_motif} »` : "."}
        </p>
      )}

      <a
        href={devisApi.urlPdf(devis.id, !pret)}
        target="_blank"
        rel="noopener"
        className="flex min-h-12 items-center justify-center rounded-xl border border-slate-300 font-semibold hover:bg-slate-50"
      >
        {pret ? "Voir le PDF" : "Aperçu du PDF (non valable)"}
      </a>

      {!devis.signe_le && (
        <div className="flex flex-col gap-1">
          <Bouton variante="secondaire" onClick={copierLien} chargement={copieLien} disabled={!pret || modifie} className="min-h-12">
            Copier le lien d&apos;acceptation en ligne
          </Bouton>
          <p className="text-xs text-texte-doux">
            {devis.lien_actif
              ? "Un lien est actif (envoyé avec l'e-mail ou copié). En copier un nouveau désactive l'ancien."
              : "Le client accepte le devis en un clic, sans compte. À envoyer par SMS ou messagerie."}
          </p>
        </div>
      )}

      {!ouvert ? (
        <Bouton onClick={() => setOuvert(true)} disabled={!pret || modifie} className="min-h-12">
          {devis.envoye_le ? "Renvoyer au client" : "Envoyer au client"}
        </Bouton>
      ) : (
        <form onSubmit={envoyer} className="flex flex-col gap-3 border-t border-bordure pt-3">
          <Champ label="E-mail du client" id="envoi-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} maxLength={254} />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="envoi-message" className="text-sm font-semibold">
              Message (facultatif)
            </label>
            <textarea
              id="envoi-message"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={4}
              maxLength={3000}
              placeholder="Laissez vide pour un message standard avec le montant et la marche à suivre."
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

function Facturation({ devis, modifie, profil }: { devis: DevisEnregistre; modifie: boolean; profil: ProfilMetier }) {
  const router = useRouter();
  const [etat, setEtat] = useState<FacturesDuDevis | null>(null);
  const [ouvert, setOuvert] = useState<"facture" | "acompte" | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chargement, setChargement] = useState(false);
  const aujourdhui = new Date().toISOString().slice(0, 10);
  const pret = devis.a_completer_avant_envoi.length === 0;

  useEffect(() => {
    let actif = true;
    facturesApi.duDevis(devis.id).then(
      (f) => actif && setEtat(f),
      () => actif && setEtat({ factures: [], facture_possible: true, acompte_possible: true, acomptes_pourcentage: 0 }),
    );
    return () => {
      actif = false;
    };
  }, [devis.id]);

  async function emettre(action: () => Promise<{ id: string }>) {
    setErreur(null);
    setChargement(true);
    try {
      const creee = await action();
      router.push(`/factures/${creee.id}`);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Erreur inconnue");
      setChargement(false);
    }
  }

  function facture(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    emettre(() =>
      facturesApi.emettre(devis.id, { date_execution: String(f.get("date_execution")), client_siren: String(f.get("client_siren")) }),
    );
  }

  function acompte(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const pourcentage = lireNombre(String(new FormData(e.currentTarget).get("pourcentage")));
    if (!(pourcentage > 0 && pourcentage < 100)) return setErreur("Pourcentage entre 1 et 99.");
    emettre(() => facturesApi.acompte(devis.id, pourcentage));
  }

  if (!etat) return null;
  const bloque = !pret || modifie;
  return (
    <section aria-labelledby="titre-facture" className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <h2 id="titre-facture" className="font-semibold">
        Factures
      </h2>
      {etat.factures.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {etat.factures.map((f) => (
            <li key={f.id}>
              <Link href={`/factures/${f.id}`} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-50">
                <span className="text-sm">
                  {NOMS_FACTURE[f.type]} {f.numero}
                </span>
                <span className="flex items-center gap-2 text-sm">
                  <span className="tabular-nums">{euros.format(f.total_ttc)}</span>
                  <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${STATUTS_FACTURE[f.statut].style}`}>
                    {STATUTS_FACTURE[f.statut].libelle}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {!pret && etat.facture_possible && <p className="text-sm text-texte-doux">Complétez d&apos;abord le devis (voir ci-dessus).</p>}
      <Erreur message={erreur} />

      {ouvert === "facture" ? (
        <form onSubmit={facture} className="flex flex-col gap-3 border-t border-bordure pt-3">
          <Champ label={profil.finPrestation} name="date_execution" type="date" required defaultValue={aujourdhui} max={aujourdhui} />
          <Champ label="SIREN du client (s'il est professionnel)" name="client_siren" inputMode="numeric" maxLength={17} aide="Laissez vide pour un particulier." />
          <p className="text-sm text-texte-doux">
            La facture reprend les lignes du devis
            {etat.acomptes_pourcentage > 0 ? " et déduit les acomptes déjà facturés" : ""}. Une fois créée, elle ne peut plus être
            modifiée (une erreur se corrige par un avoir).
          </p>
          <div className="flex gap-2">
            <Bouton type="button" variante="secondaire" onClick={() => setOuvert(null)} className="flex-1">
              Annuler
            </Bouton>
            <Bouton type="submit" chargement={chargement} className="flex-1">
              Créer la facture
            </Bouton>
          </div>
        </form>
      ) : ouvert === "acompte" ? (
        <form onSubmit={acompte} className="flex flex-col gap-3 border-t border-bordure pt-3">
          <Champ
            label="Pourcentage du devis"
            name="pourcentage"
            inputMode="decimal"
            required
            defaultValue="30"
            aide={
              etat.acomptes_pourcentage > 0
                ? `Déjà facturé en acomptes : ${ecrireNombre(etat.acomptes_pourcentage)} %.`
                : "Le montant est calculé sur le total du devis, taux de TVA par taux de TVA."
            }
          />
          <div className="flex gap-2">
            <Bouton type="button" variante="secondaire" onClick={() => setOuvert(null)} className="flex-1">
              Annuler
            </Bouton>
            <Bouton type="submit" chargement={chargement} className="flex-1">
              Créer l&apos;acompte
            </Bouton>
          </div>
        </form>
      ) : (
        etat.facture_possible && (
          <div className="flex flex-col gap-2">
            {etat.acompte_possible && (
              <Bouton variante="secondaire" onClick={() => setOuvert("acompte")} disabled={bloque} className="min-h-12">
                Facture d&apos;acompte
              </Bouton>
            )}
            <Bouton variante="secondaire" onClick={() => setOuvert("facture")} disabled={bloque} className="min-h-12">
              {etat.acomptes_pourcentage > 0 ? "Facture du solde" : "Créer la facture"}
            </Bouton>
          </div>
        )
      )}
    </section>
  );
}
