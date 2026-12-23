"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Bouton, Champ, Erreur } from "@/components/ui";
import { prixApi, type ComparaisonPrix, type DevisEnregistre, type EtatPrix, type OffrePrix } from "@/lib/api";
import { euros } from "@/lib/devis";
import { locale } from "@/lib/i18n/format";

const dateCourte = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { day: "2-digit", month: "2-digit" });
const coefTexte = (k: number) => `× ${k.toLocaleString(locale())}`;

function remise(o: OffrePrix): number | null {
  const paye = o.prix_ht ?? o.prix_ttc;
  if (!o.promo || !o.prix_avant_promo || !paye) return null;
  return Math.round((1 - paye / o.prix_avant_promo) * 100);
}

function Prix({ o }: { o: OffrePrix }) {
  if (o.prix_ht !== null) return <>{euros.format(o.prix_ht)} HT</>;
  return (
    <>
      {euros.format(o.prix_ttc ?? 0)} TTC <span className="font-normal text-texte-doux">({euros.format(o.prix_reference_ht)} HT)</span>
    </>
  );
}

function Offre({ o, coef, meilleure, utiliser, occupe }: {
  o: OffrePrix; coef: number; meilleure: boolean; utiliser: () => void; occupe: boolean;
}) {
  const r = remise(o);
  return (
    <li className={`flex flex-col gap-1 rounded-xl border p-3 ${meilleure ? "border-green-300 bg-green-50" : "border-bordure"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">{o.fournisseur}</span>
        {meilleure && <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">Moins cher</span>}
        {o.promo && (
          <span className="rounded-full bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800">
            Promo{r ? ` −${r} %` : ""}{o.fin_promo ? ` jusqu'au ${dateCourte(o.fin_promo)}` : ""}
          </span>
        )}
      </div>
      <p className="text-sm">
        <strong><Prix o={o} /></strong>
        {o.promo && o.prix_avant_promo && (
          <span className="ml-2 text-texte-doux line-through">{euros.format(o.prix_avant_promo)}</span>
        )}
      </p>
      <p className="text-xs text-texte-doux">
        {o.origine === "document" ? (
          <>Votre tarif « {o.source} »</>
        ) : (
          <>
            Prix public relevé le {o.releve_le ? dateCourte(o.releve_le) : "—"} sur{" "}
            <a href={o.url ?? "#"} target="_blank" rel="noopener noreferrer" className="font-semibold text-primaire underline">
              {o.source}
            </a>{" "}
            : indicatif, à vérifier
          </>
        )}
      </p>
      <button
        onClick={utiliser}
        disabled={occupe}
        className="mt-1 min-h-11 self-start rounded-lg border border-slate-300 px-3 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
      >
        Utiliser : {euros.format(Math.round(o.prix_reference_ht * coef * 100) / 100)} HT
        {coef !== 1 && <span className="font-normal text-texte-doux"> ({coefTexte(coef)})</span>}
      </button>
    </li>
  );
}

/** Sur un devis : compare le prix de chaque fourniture avec les tarifs fournisseurs et internet. */
export function ComparaisonPrixFournisseurs({ devis, modifie, apresReprise }: {
  devis: DevisEnregistre; modifie: boolean; apresReprise: (d: DevisEnregistre) => void;
}) {
  const [etat, setEtat] = useState<EtatPrix | null>(null);
  const [internet, setInternet] = useState(false);
  const [resultat, setResultat] = useState<ComparaisonPrix | null>(null);
  const [chargement, setChargement] = useState(false);
  const [occupe, setOccupe] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);

  useEffect(() => {
    let actif = true;
    prixApi.etat().then((e) => actif && setEtat(e), () => {});
    return () => {
      actif = false;
    };
  }, []);

  if (devis.signe_le) return null;
  const internetPossible = !!etat && etat.internet_disponible && etat.quota_mensuel > 0;

  async function comparer() {
    setErreur(null);
    setChargement(true);
    try {
      const r = await prixApi.comparer(devis.id, internet && internetPossible);
      setResultat(r);
      if (etat && r.internet.fait) setEtat({ ...etat, recherches_restantes: r.internet.restantes });
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "La comparaison a échoué.");
    } finally {
      setChargement(false);
    }
  }

  async function utiliser(ligneId: string, o: OffrePrix) {
    setErreur(null);
    setOccupe(ligneId);
    try {
      apresReprise(await prixApi.reprendre(devis.id, ligneId, o));
      setResultat((r) => r && { ...r, lignes: r.lignes.filter((l) => l.ligne_id !== ligneId) });
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Le prix n'a pas pu être repris.");
    } finally {
      setOccupe(null);
    }
  }

  return (
    <section aria-labelledby="titre-prix" className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <h2 id="titre-prix" className="font-semibold">Prix fournisseurs</h2>
      <p className="text-sm text-texte-doux">
        Comparez vos fournitures avec vos tarifs fournisseurs{internetPossible ? " et les prix en ligne" : ""} : meilleur prix et
        promotions en cours.
      </p>
      {internetPossible && (
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={internet} onChange={(e) => setInternet(e.target.checked)} className="h-5 w-5" />
          <span>
            Chercher aussi sur internet
            <span className="block text-texte-doux">
              {etat.recherches_restantes} recherche{etat.recherches_restantes > 1 ? "s" : ""} restante
              {etat.recherches_restantes > 1 ? "s" : ""} ce mois-ci
            </span>
          </span>
        </label>
      )}
      {modifie && <p className="text-sm text-texte-doux">Enregistrez vos modifications avant de comparer.</p>}
      <Bouton variante="secondaire" onClick={comparer} chargement={chargement} disabled={modifie} className="min-h-12">
        Comparer les prix
      </Bouton>
      <Erreur message={erreur} />

      {resultat && (
        <div className="flex flex-col gap-4">
          {resultat.internet.message && (
            <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{resultat.internet.message}</p>
          )}
          {resultat.lignes.length === 0 && <p className="text-sm text-texte-doux">Aucune fourniture à comparer dans ce devis.</p>}
          {resultat.lignes.map((l) => (
            <div key={l.ligne_id} className="flex flex-col gap-2">
              <p className="text-sm">
                <strong>{l.libelle}</strong>
                <span className="block text-texte-doux">Dans le devis : {euros.format(l.prix_actuel)} HT</span>
              </p>
              {l.offres.length === 0 ? (
                <p className="text-sm text-texte-doux">Aucun prix trouvé.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {l.offres.slice(0, 4).map((o, i) => (
                    <Offre
                      key={`${o.fournisseur}-${o.url ?? o.source}-${i}`}
                      o={o}
                      coef={resultat.coef_marge}
                      meilleure={i === 0 && l.offres.length > 1}
                      utiliser={() => utiliser(l.ligne_id, o)}
                      occupe={occupe !== null}
                    />
                  ))}
                </ul>
              )}
            </div>
          ))}
          <p className="text-xs text-texte-doux">
            « Utiliser » applique votre coefficient ({coefTexte(resultat.coef_marge)}) au prix d&apos;achat. Réglage dans{" "}
            <Link href="/entreprise#prix-fournisseurs" className="font-semibold text-primaire underline">Mon entreprise</Link>.
          </p>
        </div>
      )}
    </section>
  );
}

/** Dans « Mon entreprise » : fournisseurs suivis et coefficient de marge. */
export function ReglagesPrixFournisseurs() {
  const [etat, setEtat] = useState<EtatPrix | null>(null);
  const [fournisseurs, setFournisseurs] = useState<string[]>([]);
  const [nouveau, setNouveau] = useState("");
  const [coef, setCoef] = useState("1");
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [enregistrement, setEnregistrement] = useState(false);

  function charger(e: EtatPrix) {
    setEtat(e);
    setFournisseurs(e.fournisseurs);
    setCoef(e.coef_marge.toLocaleString("fr-FR"));
  }

  useEffect(() => {
    let actif = true;
    prixApi.etat().then((e) => actif && charger(e), () => {});
    return () => {
      actif = false;
    };
  }, []);

  function ajouter(nom: string) {
    const n = nom.trim();
    if (n && !fournisseurs.some((f) => f.toLowerCase() === n.toLowerCase())) setFournisseurs([...fournisseurs, n]);
    setNouveau("");
  }

  async function enregistrer() {
    setErreur(null);
    setMessage(null);
    const k = Number(coef.replace(",", "."));
    if (!(k >= 1 && k <= 5)) return setErreur("Le coefficient doit être entre 1 et 5 (1,30 = prix d'achat + 30 %).");
    setEnregistrement(true);
    try {
      charger(await prixApi.regler({ fournisseurs, coef_marge: k }));
      setMessage("Réglages enregistrés.");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "L'enregistrement a échoué.");
    } finally {
      setEnregistrement(false);
    }
  }

  if (!etat) return null;
  return (
    <section id="prix-fournisseurs" className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <h2 className="font-semibold">Prix fournisseurs</h2>
      <p className="text-sm text-texte-doux">
        Dicto compare vos fournitures avec les tarifs fournisseurs de vos documents
        {etat.internet_disponible && etat.quota_mensuel > 0
          ? ` et cherche les prix en ligne chez ces fournisseurs (${etat.recherches_restantes} recherches restantes ce mois-ci sur ${etat.quota_mensuel}).`
          : "."}
      </p>
      <Champ
        id="coef-marge"
        label="Coefficient sur le prix d'achat"
        aide="1,30 = prix d'achat + 30 %. Appliqué quand vous reprenez un prix fournisseur."
        inputMode="decimal"
        value={coef}
        onChange={(e) => setCoef(e.target.value)}
      />
      <div className="flex flex-col gap-2">
        <p className="text-sm font-semibold">Vos fournisseurs</p>
        {fournisseurs.length === 0 && <p className="text-sm text-texte-doux">Aucun pour l&apos;instant.</p>}
        <ul className="flex flex-wrap gap-2">
          {fournisseurs.map((f) => (
            <li key={f} className="flex items-center gap-1 rounded-full bg-slate-100 py-1 pl-3 pr-1 text-sm">
              {f}
              <button
                onClick={() => setFournisseurs(fournisseurs.filter((x) => x !== f))}
                aria-label={`Retirer ${f}`}
                className="flex h-8 w-8 items-center justify-center rounded-full hover:bg-slate-200"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
        {etat.fournisseurs_detectes.filter((f) => !fournisseurs.includes(f)).length > 0 && (
          <div className="flex flex-col gap-1">
            <p className="text-sm text-texte-doux">Trouvés dans vos documents :</p>
            <ul className="flex flex-wrap gap-2">
              {etat.fournisseurs_detectes.filter((f) => !fournisseurs.includes(f)).map((f) => (
                <li key={f}>
                  <button onClick={() => ajouter(f)} className="min-h-9 rounded-full border border-dashed border-slate-400 px-3 text-sm hover:bg-slate-50">
                    + {f}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ajouter(nouveau);
          }}
          className="flex items-end gap-2"
        >
          <div className="flex-1">
            <Champ id="nouveau-fournisseur" label="Ajouter un fournisseur" value={nouveau} onChange={(e) => setNouveau(e.target.value)} maxLength={60} />
          </div>
          <button type="submit" className="min-h-12 rounded-lg border border-slate-300 px-4 text-sm font-semibold hover:bg-slate-50">
            Ajouter
          </button>
        </form>
      </div>
      <Erreur message={erreur} />
      {message && <p role="status" className="text-sm text-green-800">{message}</p>}
      <Bouton variante="secondaire" onClick={enregistrer} chargement={enregistrement} className="min-h-12">
        Enregistrer les réglages
      </Bouton>
    </section>
  );
}
