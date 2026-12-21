"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { ReglagesPrixFournisseurs } from "@/components/PrixFournisseurs";
import { Protege } from "@/components/Protege";
import { Bouton, Champ, Erreur } from "@/components/ui";
import { entrepriseApi, type ProfilEntreprise, type ProfilSortie } from "@/lib/api";
import { LISTE_METIERS, metier, type Metier } from "@/lib/metiers";
import { mentionFranchise } from "@/lib/legal";

const FORMES = ["EI", "EI (micro-entreprise)", "EURL", "SARL", "SASU", "SAS", "Autre"];

const CHAMPS: (keyof ProfilEntreprise)[] = [
  "nom", "forme_juridique", "capital", "adresse", "code_postal", "ville", "telephone", "email_contact", "siret",
  "immatriculation", "tva_intracom", "franchise_tva", "assurance_nom", "assurance_coordonnees", "assurance_contrat",
  "assurance_zone", "mediateur_nom", "mediateur_site", "validite_jours", "devis_gratuit", "conditions_paiement", "gestion_dechets",
  "delai_paiement_jours", "metier", "metier_precision", "clients_particuliers", "relances_auto",
];

function versProfil(p: ProfilSortie): ProfilEntreprise {
  return Object.fromEntries(CHAMPS.map((c) => [c, p[c] ?? ""])) as ProfilEntreprise;
}

export default function MonEntreprise() {
  return (
    <Protege>
      {() => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-44">
            <header className="flex items-center gap-1">
              <Link href="/securite" aria-label="Retour au compte" className="-ml-3 flex h-11 w-11 items-center justify-center text-xl">
                ←
              </Link>
              <div>
                <h1 className="text-lg font-semibold">Mon entreprise</h1>
                <p className="text-sm text-texte-doux">Ces informations sont imprimées sur vos devis.</p>
              </div>
            </header>
            <Formulaire />
            <ReglagesPrixFournisseurs />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Section({ titre, aide, children }: { titre: string; aide?: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-4 rounded-2xl border border-bordure bg-white p-4">
      <legend className="sr-only">{titre}</legend>
      <div>
        <h2 className="font-semibold">{titre}</h2>
        {aide && <p className="text-sm text-texte-doux">{aide}</p>}
      </div>
      {children}
    </fieldset>
  );
}

function Formulaire() {
  const [serveur, setServeur] = useState<ProfilSortie | null>(null);
  const [profil, setProfil] = useState<ProfilEntreprise | null>(null);
  const [reference, setReference] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [enregistrement, setEnregistrement] = useState(false);
  const [versionLogo, setVersionLogo] = useState(0); // force le rechargement de l'image après un envoi
  const fichierLogo = useRef<HTMLInputElement>(null);

  function charger(p: ProfilSortie) {
    const v = versProfil(p);
    setServeur(p);
    setProfil(v);
    setReference(JSON.stringify(v));
  }

  useEffect(() => {
    entrepriseApi.lire().then(charger, (e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
  }, []);

  if (!profil || !serveur) return erreur ? <Erreur message={erreur} /> : <p role="status">Chargement…</p>;

  const lectureSeule = !serveur.modifiable;
  const modifie = JSON.stringify(profil) !== reference;
  const changer = (champs: Partial<ProfilEntreprise>) => {
    setMessage(null);
    setProfil({ ...profil, ...champs });
  };
  const texte = (champ: keyof ProfilEntreprise) => ({
    id: champ,
    value: String(profil[champ] ?? ""),
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => changer({ [champ]: e.target.value }),
    disabled: lectureSeule,
  });

  async function enregistrer(e: React.FormEvent) {
    e.preventDefault();
    setErreur(null);
    setEnregistrement(true);
    try {
      charger(await entrepriseApi.modifier({ ...profil!, email_contact: profil!.email_contact || null, validite_jours: Number(profil!.validite_jours) || 30, delai_paiement_jours: Number(profil!.delai_paiement_jours) || 0 }));
      setMessage("Informations enregistrées.");
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "L'enregistrement a échoué.");
    } finally {
      setEnregistrement(false);
    }
  }

  async function envoyerLogo(fichier: File | undefined) {
    if (!fichier) return;
    setErreur(null);
    try {
      const p = await entrepriseApi.envoyerLogo(fichier);
      setServeur(p);
      setVersionLogo((v) => v + 1);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Envoi du logo impossible.");
    } finally {
      if (fichierLogo.current) fichierLogo.current.value = "";
    }
  }

  return (
    <form onSubmit={enregistrer} className="flex flex-col gap-5">
      {serveur.manquants.length > 0 ? (
        <div role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>Pour envoyer des devis conformes, complétez :</strong> {serveur.manquants.join(", ")}.
        </div>
      ) : (
        <p role="status" className="rounded-2xl border border-green-200 bg-green-50 p-4 text-sm text-green-900">
          <strong>Tout est prêt :</strong> vos devis comportent les mentions obligatoires.
        </p>
      )}
      {lectureSeule && <p className="text-sm text-texte-doux">Seul le responsable de l&apos;entreprise peut modifier ces informations.</p>}

      <Section titre="Logo" aide="PNG ou JPEG, 2 Mo maximum. Il apparaît en haut de vos devis.">
        {serveur.a_un_logo && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={`${entrepriseApi.urlLogo()}?v=${versionLogo}`} alt="Logo actuel" className="max-h-20 max-w-48 self-start object-contain" />
        )}
        {!lectureSeule && (
          <div className="flex gap-2">
            <label className="flex min-h-11 cursor-pointer items-center rounded-xl border border-slate-300 px-4 text-sm font-semibold hover:bg-slate-50">
              {serveur.a_un_logo ? "Changer le logo" : "Ajouter un logo"}
              <input ref={fichierLogo} type="file" accept="image/png,image/jpeg" className="sr-only" onChange={(e) => envoyerLogo(e.target.files?.[0])} />
            </label>
            {serveur.a_un_logo && (
              <button type="button" onClick={async () => setServeur(await entrepriseApi.supprimerLogo())} className="min-h-11 px-3 text-sm font-semibold text-red-700 underline">
                Retirer
              </button>
            )}
          </div>
        )}
      </Section>

      <Section titre="Activité" aide="Adapte les exemples, les consignes à l'IA et les mentions imprimées sur vos devis et factures.">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="metier" className="text-sm font-semibold">
            Votre activité
          </label>
          <select
            id="metier"
            value={profil.metier}
            onChange={(e) => {
              const nouveau = e.target.value as Metier;
              // Conditions de paiement restées « par défaut » : on reprend celles du nouveau métier
              const conditions =
                profil.conditions_paiement === metier(profil.metier).conditionsPaiement
                  ? metier(nouveau).conditionsPaiement
                  : profil.conditions_paiement;
              changer({ metier: nouveau, conditions_paiement: conditions });
            }}
            disabled={lectureSeule}
            className="min-h-13 rounded-xl border border-slate-300 bg-white px-3"
          >
            {LISTE_METIERS.map((m) => (
              <option key={m.valeur} value={m.valeur}>
                {m.libelle}
              </option>
            ))}
          </select>
        </div>
        {profil.metier === "autre" && (
          <Champ
            label="Précisez votre activité"
            aide="Facultatif. Ex. paysagiste, photographe, formateur."
            {...texte("metier_precision")}
            maxLength={80}
          />
        )}
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            checked={profil.clients_particuliers}
            onChange={(e) => changer({ clients_particuliers: e.target.checked })}
            disabled={lectureSeule}
            className="h-5 w-5"
          />
          Je travaille aussi pour des particuliers
        </label>
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={profil.relances_auto}
            onChange={(e) => changer({ relances_auto: e.target.checked })}
            disabled={lectureSeule}
            className="mt-0.5 h-5 w-5"
          />
          <span>
            Relancer mes clients automatiquement par e-mail
            <span className="block text-texte-doux">
              Facture non payée : le lendemain de l&apos;échéance, puis tous les 7 jours (3 fois au plus). Devis sans réponse :
              une fois, 7 jours après l&apos;envoi. Le client vous répond directement.
            </span>
          </span>
        </label>
      </Section>

      <Section titre="Identité">
        <Champ label="Nom de l'entreprise" {...texte("nom")} required maxLength={200} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="forme_juridique" className="text-sm font-semibold">
            Forme juridique
          </label>
          <select
            id="forme_juridique"
            value={profil.forme_juridique}
            onChange={(e) => changer({ forme_juridique: e.target.value })}
            disabled={lectureSeule}
            className="min-h-13 rounded-xl border border-slate-300 bg-white px-3"
          >
            <option value="">— Choisir —</option>
            {FORMES.map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </div>
        {!profil.forme_juridique.startsWith("EI") && <Champ label="Capital social" {...texte("capital")} placeholder="Ex. : 5 000 €" maxLength={40} />}
        <Champ label="SIRET" {...texte("siret")} inputMode="numeric" placeholder="14 chiffres" maxLength={20} />
        <Champ label="Immatriculation (RM ou RCS)" {...texte("immatriculation")} placeholder="Ex. : RM 732 829 320 Toulouse" maxLength={80} />
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={profil.franchise_tva} onChange={(e) => changer({ franchise_tva: e.target.checked })} disabled={lectureSeule} className="h-5 w-5" />
          Franchise en base de TVA (pas de TVA facturée : « {mentionFranchise()} »)
        </label>
        <Champ
          label={profil.franchise_tva ? "N° de TVA intracommunautaire (facultatif)" : "N° de TVA intracommunautaire"}
          aide={
            profil.franchise_tva
              ? "Sans lui, vos factures partent en PDF simple : la facture électronique (Factur-X) l'exige. Il se demande gratuitement à votre service des impôts."
              : "Obligatoire pour émettre une facture."
          }
          {...texte("tva_intracom")}
          placeholder="FR + 11 caractères"
          maxLength={20}
        />
      </Section>

      <Section titre="Coordonnées">
        <Champ label="Adresse" {...texte("adresse")} maxLength={200} autoComplete="street-address" />
        <div className="grid grid-cols-[2fr_3fr] gap-3 [&>*]:min-w-0">
          <Champ label="Code postal" {...texte("code_postal")} inputMode="numeric" maxLength={5} autoComplete="postal-code" />
          <Champ label="Ville" {...texte("ville")} maxLength={100} autoComplete="address-level2" />
        </div>
        <Champ label="Téléphone" {...texte("telephone")} type="tel" maxLength={30} />
        <Champ label="E-mail de contact" {...texte("email_contact")} type="email" maxLength={254} aide="Les clients qui répondent à un devis écrivent à cette adresse." />
      </Section>

      <Section titre={metier(profil.metier).assurance} aide={metier(profil.metier).assuranceAide}>
        <Champ label="Assureur" {...texte("assurance_nom")} placeholder="Ex. : MAAF Pro" maxLength={120} />
        <Champ label="Coordonnées de l'assureur" {...texte("assurance_coordonnees")} placeholder="Adresse ou téléphone" maxLength={200} />
        <Champ label="N° de contrat" {...texte("assurance_contrat")} maxLength={60} />
        {metier(profil.metier).batiment && <Champ label="Zone couverte" {...texte("assurance_zone")} maxLength={120} />}
      </Section>

      {profil.clients_particuliers && (
        <Section
          titre="Médiateur de la consommation"
          aide="Obligatoire dès que vous travaillez pour des particuliers. Votre fédération ou votre ordre professionnel peut vous en proposer un."
        >
          <Champ label="Nom du médiateur" {...texte("mediateur_nom")} placeholder="Ex. : CM2C" maxLength={120} />
          <Champ label="Site ou adresse du médiateur" {...texte("mediateur_site")} placeholder="Ex. : www.cm2c.net" maxLength={200} />
        </Section>
      )}

      <Section titre="Conditions de vos devis">
        <Champ label="Durée de validité (jours)" {...texte("validite_jours")} inputMode="numeric" maxLength={3} />
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={profil.devis_gratuit} onChange={(e) => changer({ devis_gratuit: e.target.checked })} disabled={lectureSeule} className="h-5 w-5" />
          Devis gratuit
        </label>
        <ZoneTexte label="Conditions de paiement" valeur={profil.conditions_paiement} changer={(v) => changer({ conditions_paiement: v })} max={300} lectureSeule={lectureSeule} />
        <Champ label="Délai de paiement des factures (jours)" {...texte("delai_paiement_jours")} inputMode="numeric" maxLength={2} aide="60 jours au plus. 0 = paiement à réception." />
        {metier(profil.metier).batiment && (
          <ZoneTexte label="Gestion des déchets du chantier" valeur={profil.gestion_dechets} changer={(v) => changer({ gestion_dechets: v })} max={400} lectureSeule={lectureSeule} />
        )}
      </Section>

      {!lectureSeule && (
        <div className="fixed inset-x-0 bottom-[4.5rem] z-10 border-t border-bordure bg-white/95 backdrop-blur">
          <div className="mx-auto flex max-w-md flex-col gap-1.5 px-5 py-3">
            <Erreur message={erreur} />
            <div className="flex items-center gap-3">
              <p role="status" className="flex-1 text-sm text-texte-doux">
                {modifie ? "Modifications non enregistrées" : (message ?? "Tout est enregistré")}
              </p>
              <Bouton type="submit" chargement={enregistrement} disabled={!modifie} className="min-h-12 px-6">
                Enregistrer
              </Bouton>
            </div>
          </div>
        </div>
      )}
    </form>
  );
}

function ZoneTexte({ label, valeur, changer, max, lectureSeule }: { label: string; valeur: string; changer: (v: string) => void; max: number; lectureSeule: boolean }) {
  const id = label.replace(/\W+/g, "-").toLowerCase();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <textarea
        id={id}
        value={valeur}
        onChange={(e) => changer(e.target.value)}
        maxLength={max}
        rows={3}
        disabled={lectureSeule}
        className="rounded-xl border border-slate-300 bg-white p-3 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
      />
    </div>
  );
}
