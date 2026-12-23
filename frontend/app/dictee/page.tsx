"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { DevisPropose } from "@/components/DevisPropose";
import { PassageSurligne } from "@/components/PassageSurligne";
import { Protege } from "@/components/Protege";
import { Bouton, Erreur } from "@/components/ui";
import { demarrerEnregistrement, type Enregistrement } from "@/lib/enregistreur";
import {
  devisApi,
  dicteeApi,
  documentsApi,
  type DevisPropose as Devis,
  type EtatMoteur,
  type EtatTranscription,
  type ResultatRecherche,
} from "@/lib/api";
import { metier, type ProfilMetier } from "@/lib/metiers";

const DUREE_MAX = 5 * 60; // secondes, comme l'API
const BROUILLON = "dicto-brouillon"; // texte et devis gardés si on recharge la page (onglet seulement)

// Ce qu'un bon devis doit contenir : repéré dans le texte, pour aider à ne rien oublier.
// Les motifs portent sur le texte en minuscules SANS accents (« déposée » → « deposee ») ;
// (?:^|[^a-z0-9]) remplace \b, qui ne marche pas avec les lettres accentuées en JavaScript.
const D = "(?:^|[^a-z0-9])";
/** Un des mots de la liste, entier (« per » ne trouve pas « perceuse »). */
const mots = (liste: string) => (texte: string) => new RegExp(`${D}(?:${liste})(?![a-z])`).test(texte);
/** Un mot qui commence ainsi (« depos » trouve « dépose », « déposée », « déposer »). */
const debuts = (liste: string) => (texte: string) => new RegExp(`${D}(?:${liste})`).test(texte);

type Point = { titre: string; exemple: string; present: (normalise: string, brut: string) => boolean };

/** Pour les métiers hors bâtiment : qui, quoi en quelle quantité, et quand. */
const A_PRECISER_SERVICES: Point[] = [
  {
    titre: "Le client",
    exemple: "« pour la SARL Dupont », « pour M. Leroy »",
    present: (n) => mots("m\\.|mme|mr|monsieur|madame|clients?|clientes?|chez|pour|sarl|sas|sasu|eurl|sci|association|societe|entreprise|cabinet")(n),
  },
  {
    titre: "Les quantités",
    exemple: "« 12 mois », « 2 heures », « 3 salariés »",
    present: (n) => /\d+(?:[.,]\d+)?\s*(?:h|heures?|jours?|demi-journees?|mois|ans?|annees?|fois|personnes?|participants?|salaries?|bulletins?|actes?|u)(?![a-z])/.test(n),
  },
  {
    titre: "Le délai ou la date",
    exemple: "« à partir de janvier », « sous 2 semaines »",
    present: (n) =>
      mots(
        "semaines?|jours?|mois|urgent|date|delai|debut|exercice|annee|janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre",
      )(n),
  },
];

const A_PRECISER: Point[] = [
  {
    titre: "Le client",
    exemple: "« chez M. Martin »",
    present: (n) => mots("m\\.|mme|mr|monsieur|madame|clients?|clientes?|chez")(n),
  },
  {
    titre: "L'adresse du chantier",
    exemple: "« à Balma, rue des Lilas »",
    // un mot de voirie, un code postal, ou « à » suivi d'un nom de ville en majuscule
    present: (n, brut) =>
      mots("rue|avenue|av\\.|chemin|impasse|allee|boulevard|bd|place|route|lotissement|residence|quartier")(n) ||
      /\b\d{5}\b/.test(n) ||
      /(?:^|\s)(?:à|a|au)\s+[A-ZÀ-Ý]/.test(brut),
  },
  {
    titre: "Les dimensions",
    exemple: "« 120 par 90 », « 6 m² »",
    present: (n) => /\d+(?:[.,]\d+)?\s*(?:m²|m2|m3|ml|m|metres?|cm|mm|x|par)(?![a-z])/.test(n),
  },
  {
    titre: "Les matériaux ou références",
    exemple: "« receveur extra-plat », « mitigeur thermostatique »",
    present: (n) =>
      mots(
        "receveur|carrelage|faience|paroi|mitigeur|ballon|chauffe-eau|wc|lavabo|vasque|meuble|robinet|tuyau|per|cuivre|pvc|parquet|peinture|placo|douche|baignoire|evier|radiateur|chaudiere|[a-z]{2,4}-\\d+[a-z0-9]*",
      )(n),
  },
  {
    titre: "La dépose de l'existant",
    exemple: "« dépose de l'ancienne baignoire »",
    present: (n) => debuts("depos|demont|enlev|retir|evacu|existant|ancien|casse")(n),
  },
  {
    titre: "Le délai ou la date",
    exemple: "« début en mars », « sous 2 semaines »",
    present: (n) =>
      mots(
        "semaines?|jours?|mois|urgent|date|delai|debut|janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre|lundi|mardi|mercredi|jeudi|vendredi|samedi",
      )(n),
  },
];

function sansAccents(texte: string) {
  return texte.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

function duree(s: number) {
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

type Etape = "attente" | "enregistrement" | "transcription";

export default function Dictee() {
  return (
    <Protege>
      {(moi) => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
            <header className="flex items-center gap-3">
              <Link href="/" aria-label="Retour à l'accueil" className="flex h-11 w-11 items-center justify-center rounded-full border border-bordure bg-white text-xl">
                ‹
              </Link>
              <div>
                <h1 className="text-2xl font-bold">Nouveau devis</h1>
                <p className="text-sm text-texte-doux">Décrivez {metier(moi.metier).quoi} comme à un collègue.</p>
              </div>
            </header>
            <Studio profil={metier(moi.metier)} />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Studio({ profil }: { profil: ProfilMetier }) {
  const [moteur, setMoteur] = useState<EtatTranscription | null>(null);
  const [etape, setEtape] = useState<Etape>("attente");
  const [secondes, setSecondes] = useState(0);
  const [niveau, setNiveau] = useState(0);
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [redaction, setRedaction] = useState<EtatMoteur | null>(null);
  const [devis, setDevis] = useState<Devis | null>(null);
  const [devisPour, setDevisPour] = useState("");
  const [enGeneration, setEnGeneration] = useState(false);
  const [erreurDevis, setErreurDevis] = useState<string | null>(null);
  const [restaure, setRestaure] = useState(false);
  const enregistrement = useRef<Enregistrement | null>(null);
  const zoneTexte = useRef<HTMLTextAreaElement>(null);
  const resultat = useRef<HTMLDivElement>(null);
  const router = useRouter();
  const [sauvegarde, setSauvegarde] = useState(false);
  const [erreurSauvegarde, setErreurSauvegarde] = useState<string | null>(null);

  // Le brouillon de l'IA devient un vrai devis, modifiable
  async function enregistrerDevis() {
    if (!devis) return;
    setErreurSauvegarde(null);
    setSauvegarde(true);
    try {
      const d = await devisApi.creer({
        titre: devis.titre,
        client: devis.client,
        adresse: devis.adresse,
        delai: devis.delai ?? "",
        taux_tva: devis.taux_tva,
        dictee: devisPour,
        suggestions: devis.suggestions,
        lignes: devis.lignes.map((l) => ({
          libelle: l.libelle,
          quantite: l.quantite,
          unite: l.unite,
          prix_unitaire: l.prix_unitaire,
          statut: l.statut,
          remarque: l.remarque,
          source: l.source,
        })),
      });
      try {
        sessionStorage.removeItem(BROUILLON);
      } catch {}
      setRestaure(false); // ne pas réécrire le brouillon pendant la navigation
      router.push(`/devis/${d.id}`);
    } catch (e) {
      setErreurSauvegarde(e instanceof Error ? e.message : "L'enregistrement a échoué.");
      setSauvegarde(false);
    }
  }

  // Brouillon gardé dans l'onglet : un rechargement ne perd ni la dictée ni le devis
  useEffect(() => {
    try {
      const b = JSON.parse(sessionStorage.getItem(BROUILLON) ?? "null");
      if (b) {
        // sessionStorage n'existe que dans le navigateur : la lecture se fait forcément après le montage
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setTexte(b.texte ?? "");
        setDevis(b.devis ?? null);
        setDevisPour(b.devisPour ?? "");
      }
    } catch {}
    setRestaure(true);
  }, []);
  useEffect(() => {
    if (!restaure) return;
    try {
      sessionStorage.setItem(BROUILLON, JSON.stringify({ texte, devis, devisPour }));
    } catch {}
  }, [texte, devis, devisPour, restaure]);

  async function generer() {
    setErreurDevis(null);
    setEnGeneration(true);
    try {
      const d = await dicteeApi.generer(texte.trim());
      setDevis(d);
      setDevisPour(texte.trim());
      setTimeout(() => resultat.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (e) {
      setErreurDevis(e instanceof Error ? e.message : "La génération a échoué.");
    } finally {
      setEnGeneration(false);
    }
  }

  function recommencer() {
    setTexte("");
    setDevis(null);
    setDevisPour("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  useEffect(() => {
    dicteeApi
      .etatGeneration()
      .then(setRedaction, () => setRedaction({ disponible: false, moteur: "?", message: "Impossible de joindre l'API." }));
  }, []);

  useEffect(() => {
    dicteeApi.etat().then(setMoteur, () => setMoteur({ disponible: false, moteur: "?", message: "Impossible de joindre l'API." }));
    return () => enregistrement.current?.annuler(); // on quitte la page : on coupe le micro
  }, []);

  // Minuteur + jauge pendant l'enregistrement
  useEffect(() => {
    if (etape !== "enregistrement") return;
    const debut = Date.now();
    let image = 0;
    const tic = setInterval(() => setSecondes(Math.floor((Date.now() - debut) / 1000)), 250);
    const jauge = () => {
      setNiveau(enregistrement.current?.niveau() ?? 0);
      image = requestAnimationFrame(jauge);
    };
    image = requestAnimationFrame(jauge);
    return () => {
      clearInterval(tic);
      cancelAnimationFrame(image);
      setNiveau(0);
    };
  }, [etape]);

  async function commencer() {
    setErreur(null);
    setSecondes(0);
    try {
      enregistrement.current = await demarrerEnregistrement();
      setEtape("enregistrement");
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Impossible d'ouvrir le micro.");
    }
  }

  async function terminer() {
    const en = enregistrement.current;
    if (!en) return;
    enregistrement.current = null;
    setEtape("transcription");
    try {
      const audio = await en.arreter();
      const { transcription } = await dicteeApi.transcrire(audio);
      // Une 2e dictée complète la première au lieu de l'écraser
      setTexte((avant) => (avant.trim() ? `${avant.trim()}\n${transcription}` : transcription));
      setTimeout(() => zoneTexte.current?.focus(), 0);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "La transcription a échoué.");
    } finally {
      setEtape("attente");
    }
  }

  function annuler() {
    enregistrement.current?.annuler();
    enregistrement.current = null;
    setEtape("attente");
  }

  // Arrêt automatique à la durée maximale
  useEffect(() => {
    if (etape === "enregistrement" && secondes >= DUREE_MAX) terminer();
  }, [secondes, etape]);

  const pret = moteur?.disponible;

  return (
    <>
      {moteur && !pret && (
        <div role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>Dictée indisponible.</strong> {moteur.message} Vous pouvez quand même écrire {profil.quoi} ci-dessous.
        </div>
      )}

      <section className="flex flex-col items-center gap-4 rounded-2xl border border-bordure bg-white p-6">
        {etape === "enregistrement" ? (
          <>
            <p className="flex items-center gap-2 text-sm font-semibold text-red-700">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-red-600" aria-hidden="true" />
              Enregistrement… <span className="tabular-nums">{duree(secondes)}</span>
              <span className="font-normal text-texte-doux">/ {duree(DUREE_MAX)}</span>
            </p>
            <Jauge niveau={niveau} />
            <button
              onClick={terminer}
              className="flex h-24 w-24 items-center justify-center rounded-full bg-red-600 text-white shadow-lg ring-8 ring-red-100 hover:bg-red-700"
              aria-label="Terminer la dictée"
            >
              <span className="h-8 w-8 rounded-md bg-white" aria-hidden="true" />
            </button>
            <div className="flex gap-4 text-sm">
              <button onClick={annuler} className="min-h-11 px-3 font-semibold text-texte-doux underline">
                Annuler
              </button>
            </div>
          </>
        ) : etape === "transcription" ? (
          <div role="status" className="flex flex-col items-center gap-3 py-6">
            <span className="h-10 w-10 animate-spin rounded-full border-4 border-blue-100 border-t-primaire" aria-hidden="true" />
            <p className="font-semibold">Transcription en cours…</p>
            <p className="text-center text-sm text-texte-doux">Faite sur le serveur Dicto : votre voix n&apos;est envoyée à personne d&apos;autre.</p>
          </div>
        ) : (
          <>
            <button
              onClick={commencer}
              disabled={!pret}
              className="flex h-24 w-24 items-center justify-center rounded-full bg-primaire text-white shadow-lg ring-8 ring-blue-50 hover:bg-primaire-fonce disabled:opacity-40"
              aria-label={texte ? "Dicter la suite" : "Commencer la dictée"}
            >
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <rect x="9" y="3" width="6" height="11" rx="3" />
                <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
              </svg>
            </button>
            <p className="text-center text-sm text-texte-doux">
              {texte ? "Appuyez pour dicter la suite (elle s'ajoute au texte)." : "Appuyez, parlez, puis appuyez à nouveau pour terminer."}
            </p>
          </>
        )}
        <Erreur message={erreur} />
      </section>

      <section className="flex flex-col gap-2">
        <label htmlFor="texte" className="text-sm font-semibold">
          Description de {profil.quoi}
        </label>
        <textarea
          id="texte"
          ref={zoneTexte}
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          rows={6}
          placeholder={profil.dicteeExemple}
          className="rounded-xl border border-slate-300 bg-white p-3.5 text-base leading-relaxed outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
        />
        <p className="text-sm text-texte-doux">Corrigez librement : c&apos;est ce texte qui servira au devis.</p>
      </section>

      {texte.trim().length > 0 && (
        <>
          <APreciser texte={texte} batiment={profil.batiment} />
          <PrixTrouves texte={texte} quoi={profil.quoi} />
          <div className="flex flex-col gap-2">
            {redaction && !redaction.disponible && (
              <p role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                <strong>Rédaction indisponible.</strong> {redaction.message}
              </p>
            )}
            <Bouton onClick={generer} chargement={enGeneration} disabled={!redaction?.disponible || texte.trim().length < 5} className="min-h-14">
              {devis ? (devisPour === texte.trim() ? "Régénérer le devis" : "Régénérer avec le texte modifié") : "Générer le devis"}
            </Bouton>
            {enGeneration && (
              <p role="status" className="text-center text-sm text-texte-doux">
                Rédaction en cours{redaction?.moteur === "ollama" ? " sur ce serveur : jusqu'à une minute" : "…"}
              </p>
            )}
            <Erreur message={erreurDevis} />
          </div>
        </>
      )}

      {devis && (
        <div ref={resultat} className="flex scroll-mt-4 flex-col gap-4">
          <DevisPropose devis={devis} />
          <Bouton onClick={enregistrerDevis} chargement={sauvegarde} className="min-h-14">
            Enregistrer et modifier le devis
          </Bouton>
          <Erreur message={erreurSauvegarde} />
          <Bouton variante="secondaire" onClick={recommencer}>
            Recommencer
          </Bouton>
        </div>
      )}
    </>
  );
}

function Jauge({ niveau }: { niveau: number }) {
  const barres = 24;
  return (
    <div className="flex h-10 items-center gap-1" aria-hidden="true">
      {Array.from({ length: barres }, (_, i) => {
        // Forme en cloche : les barres du centre montent plus haut
        const centre = 1 - Math.abs(i - (barres - 1) / 2) / (barres / 2);
        const h = Math.max(0.12, Math.min(1, niveau * (0.5 + centre)));
        return <span key={i} className="w-1.5 rounded-full bg-red-500 transition-[height] duration-75" style={{ height: `${h * 100}%` }} />;
      })}
    </div>
  );
}

function APreciser({ texte, batiment }: { texte: string; batiment: boolean }) {
  const normalise = sansAccents(texte);
  const points = (batiment ? A_PRECISER : A_PRECISER_SERVICES).map((p) => ({ ...p, ok: p.present(normalise, texte) }));
  const manquants = points.filter((p) => !p.ok).length;
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">Pensez à préciser</h2>
        <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${manquants ? "bg-amber-100 text-amber-900" : "bg-green-100 text-green-800"}`}>
          {manquants ? `${manquants} à compléter` : "Complet"}
        </span>
      </div>
      <ul className="flex flex-col gap-2 text-sm">
        {points.map((p) => (
          <li key={p.titre} className="flex gap-2.5">
            <span
              className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${p.ok ? "bg-green-600 text-white" : "border-2 border-slate-300"}`}
              aria-hidden="true"
            >
              {p.ok ? "✓" : ""}
            </span>
            <span className={p.ok ? "text-texte-doux" : ""}>
              {p.titre}
              {!p.ok && <span className="block text-texte-doux">{p.exemple}</span>}
              <span className="sr-only">{p.ok ? " : mentionné" : " : à préciser"}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Le contexte d'un passage reprend souvent le nom du document : on ne l'affiche pas deux fois. */
function sansNom(r: ResultatRecherche) {
  return r.contexte
    .split(" · ")
    .filter((partie) => partie.trim() && partie.trim() !== r.nom)
    .join(" · ");
}

function PrixTrouves({ texte, quoi }: { texte: string; quoi: string }) {
  const [resultats, setResultats] = useState<ResultatRecherche[] | null>(null);
  const [cherche, setCherche] = useState("");
  const [chargement, setChargement] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const aJour = cherche === texte.trim();

  async function chercher() {
    setErreur(null);
    setChargement(true);
    try {
      const q = texte.trim();
      setResultats(await documentsApi.rechercher(q, 4));
      setCherche(q);
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChargement(false);
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
      <div>
        <h2 className="font-semibold">Vos prix pour {quoi.replace(/^(le|la) /, (m) => (m === "le " ? "ce " : "cette "))}</h2>
        <p className="text-sm text-texte-doux">Les lignes de vos documents que l&apos;IA utilisera pour chiffrer.</p>
      </div>
      {!aJour && (
        <Bouton variante="secondaire" onClick={chercher} chargement={chargement}>
          {resultats ? "Mettre à jour avec le texte modifié" : "Voir les prix trouvés"}
        </Bouton>
      )}
      <Erreur message={erreur} />
      {resultats && resultats.length === 0 && (
        <p className="text-sm text-texte-doux">
          Rien trouvé. Ajoutez votre catalogue ou vos tarifs dans <Link href="/documents" className="font-semibold text-primaire underline">Documents</Link>.
        </p>
      )}
      {resultats && resultats.length > 0 && (
        <ol className="flex flex-col gap-3">
          {resultats.map((r, i) => (
            <li key={`${r.document_id}-${i}`} className="flex flex-col gap-1.5">
              <p className="text-sm font-semibold">
                <span translate="no">{r.nom}</span>
                {sansNom(r) && <span className="font-normal text-texte-doux"> · {sansNom(r)}</span>}
              </p>
              <PassageSurligne contenu={r.contenu} question={cherche} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
