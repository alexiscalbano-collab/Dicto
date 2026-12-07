"use client";

import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { Protege } from "@/components/Protege";
import { Bouton, Erreur, Liste } from "@/components/ui";
import { documentsApi, type Categorie, type DocumentArtisan, type DocumentDetail } from "@/lib/api";

const CATEGORIES: { valeur: Categorie; titre: string; exemple: string }[] = [
  { valeur: "tarifs", titre: "Tarifs et catalogues", exemple: "catalogue fournisseur, grille de prix, taux horaire" },
  { valeur: "ancien_devis", titre: "Anciens devis", exemple: "vos devis déjà envoyés, pour que l'IA s'en inspire" },
  { valeur: "legal", titre: "Documents légaux", exemple: "CGV, attestation décennale, mentions obligatoires" },
  { valeur: "autre", titre: "Autres", exemple: "notes, fiches techniques…" },
];

const FORMATS_ACCEPTES = ".pdf,.xlsx,.docx,.csv,.txt";

type Envoi = { cle: string; nom: string; etat: "en_cours" | "ok" | "erreur"; message?: string };

function taille(octets: number) {
  if (octets < 1024) return `${octets} o`;
  if (octets < 1024 * 1024) return `${Math.round(octets / 1024)} Ko`;
  return `${(octets / 1024 / 1024).toFixed(1).replace(".", ",")} Mo`;
}

function date(iso: string) {
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}

function Pastille({ extension }: { extension: string }) {
  const styles: Record<string, [string, string]> = {
    ".pdf": ["PDF", "bg-red-100 text-red-800"],
    ".xlsx": ["XLS", "bg-green-100 text-green-800"],
    ".csv": ["CSV", "bg-green-100 text-green-800"],
    ".docx": ["DOC", "bg-blue-100 text-blue-800"],
    ".txt": ["TXT", "bg-slate-100 text-slate-700"],
  };
  const [texte, couleur] = styles[extension] ?? ["FIC", "bg-slate-100 text-slate-700"];
  return (
    <span aria-hidden="true" className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[11px] font-bold ${couleur}`}>
      {texte}
    </span>
  );
}

function Statut({ doc }: { doc: DocumentArtisan }) {
  if (doc.statut === "pret")
    return <span className="rounded-md bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">Lu par l&apos;IA</span>;
  if (doc.statut === "vide")
    return <span className="rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Aucun texte</span>;
  return <span className="rounded-md bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Illisible</span>;
}

export default function Documents() {
  return (
    <Protege>
      {() => (
        <>
          <PageDocuments />
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function PageDocuments() {
  const [docs, setDocs] = useState<DocumentArtisan[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [categorie, setCategorie] = useState<Categorie>("tarifs");
  const [envois, setEnvois] = useState<Envoi[]>([]);
  const [survol, setSurvol] = useState(false);
  const [recherche, setRecherche] = useState("");
  const [ouvert, setOuvert] = useState<string | null>(null);
  const champFichier = useRef<HTMLInputElement>(null);

  const charger = useCallback(async () => {
    try {
      setDocs(await documentsApi.lister());
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }, []);

  useEffect(() => {
    charger();
  }, [charger]);

  async function envoyerFichiers(fichiers: FileList | File[]) {
    const liste = Array.from(fichiers);
    if (liste.length === 0) return;
    const nouveaux = liste.map((f, i) => ({ cle: `${Date.now()}-${i}`, nom: f.name, etat: "en_cours" as const }));
    setEnvois((avant) => [...nouveaux, ...avant]);

    // Un par un : plus simple à suivre, et ménage le serveur
    for (const [i, fichier] of liste.entries()) {
      const cle = nouveaux[i].cle;
      try {
        const doc = await documentsApi.envoyer(fichier, categorie);
        const message = doc.statut === "pret" ? undefined : (doc.message ?? undefined);
        setEnvois((e) => e.map((x) => (x.cle === cle ? { ...x, etat: "ok", message } : x)));
      } catch (e) {
        const message = e instanceof Error ? e.message : "Erreur inconnue";
        setEnvois((e2) => e2.map((x) => (x.cle === cle ? { ...x, etat: "erreur", message } : x)));
      }
    }
    await charger();
  }

  function deposer(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setSurvol(false);
    envoyerFichiers(e.dataTransfer.files);
  }

  const filtres = (docs ?? []).filter((d) => d.nom.toLowerCase().includes(recherche.trim().toLowerCase()));
  const nbLus = (docs ?? []).filter((d) => d.statut === "pret").length;

  return (
    <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-28">
      <header>
        <h1 className="text-2xl font-bold">Documents</h1>
        <p className="text-sm text-texte-doux">
          {docs === null
            ? "Chargement…"
            : docs.length === 0
              ? "L'IA s'appuie sur vos documents pour faire vos devis à vos prix."
              : `${docs.length} document${docs.length > 1 ? "s" : ""} · ${nbLus} lu${nbLus > 1 ? "s" : ""} par l'IA`}
        </p>
      </header>

      <Erreur message={erreur} />

      {/* Envoi */}
      <section className="flex flex-col gap-3 rounded-2xl border border-bordure bg-white p-4">
        <h2 className="font-semibold">Ajouter des documents</h2>
        <Liste
          label="Type de document"
          id="categorie"
          value={categorie}
          onChange={(e) => setCategorie(e.target.value as Categorie)}
          options={CATEGORIES}
          aide={<>Ex. : {CATEGORIES.find((c) => c.valeur === categorie)?.exemple}</>}
        />

        <label
          onDragOver={(e) => {
            e.preventDefault();
            setSurvol(true);
          }}
          onDragLeave={() => setSurvol(false)}
          onDrop={deposer}
          className={`flex min-h-28 cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-4 text-center ${survol ? "border-primaire bg-blue-50" : "border-slate-300 bg-fond"}`}
        >
          <svg
            width="28"
            height="28"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="text-primaire"
            aria-hidden="true"
          >
            <path d="M12 16V4M7 9l5-5 5 5" />
            <path d="M4 17v3h16v-3" />
          </svg>
          <span className="font-semibold text-primaire">Choisir des fichiers</span>
          <span className="text-xs text-texte-doux">ou glissez-les ici · PDF, Excel, Word, CSV, TXT · 10 Mo max</span>
          <input
            ref={champFichier}
            type="file"
            multiple
            accept={FORMATS_ACCEPTES}
            className="sr-only"
            onChange={(e) => {
              if (e.target.files) envoyerFichiers(e.target.files);
              e.target.value = "";
            }}
          />
        </label>

        {envois.length > 0 && (
          <ul className="flex flex-col gap-2" aria-live="polite">
            {envois.slice(0, 5).map((e) => (
              <li key={e.cle} className="flex items-start gap-2 text-sm">
                <span aria-hidden="true" className="mt-0.5">
                  {e.etat === "en_cours" ? "⏳" : e.etat === "ok" ? "✓" : "✕"}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{e.nom}</span>
                  <span className={e.etat === "erreur" ? "text-red-700" : "text-texte-doux"}>
                    {e.etat === "en_cours" ? "Envoi et lecture en cours…" : (e.message ?? "Ajouté et lu par l'IA")}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Liste */}
      {docs && docs.length > 0 && (
        <>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="recherche" className="sr-only">
              Rechercher un document
            </label>
            <input
              id="recherche"
              type="search"
              placeholder="Rechercher un document"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
              className="min-h-12 rounded-xl border border-slate-300 bg-white px-3.5 text-base"
            />
          </div>

          {CATEGORIES.map((c) => {
            const liste = filtres.filter((d) => d.categorie === c.valeur);
            if (liste.length === 0) return null;
            return (
              <section key={c.valeur} className="flex flex-col gap-2">
                <h2 className="text-sm font-semibold text-texte-doux">
                  {c.titre} ({liste.length})
                </h2>
                <ul className="divide-y divide-bordure overflow-hidden rounded-2xl border border-bordure bg-white">
                  {liste.map((d) => (
                    <LigneDocument
                      key={d.id}
                      doc={d}
                      ouvert={ouvert === d.id}
                      basculer={() => setOuvert(ouvert === d.id ? null : d.id)}
                      apresSuppression={async () => {
                        setOuvert(null);
                        await charger();
                      }}
                      apresModification={charger}
                    />
                  ))}
                </ul>
              </section>
            );
          })}
          {filtres.length === 0 && <p className="text-center text-sm text-texte-doux">Aucun document ne correspond à « {recherche} ».</p>}
        </>
      )}

      {docs && docs.length === 0 && (
        <p className="rounded-2xl border border-dashed border-slate-300 p-6 text-center text-sm text-texte-doux">
          Commencez par votre <strong className="text-encre">catalogue ou grille de tarifs</strong> : c&apos;est ce qui permet à l&apos;IA
          de chiffrer vos devis avec vos vrais prix.
        </p>
      )}
    </main>
  );
}

function LigneDocument({
  doc,
  ouvert,
  basculer,
  apresSuppression,
  apresModification,
}: {
  doc: DocumentArtisan;
  ouvert: boolean;
  basculer: () => void;
  apresSuppression: () => Promise<void>;
  apresModification: () => Promise<void>;
}) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [suppression, setSuppression] = useState(false);
  const [changement, setChangement] = useState(false);

  useEffect(() => {
    if (ouvert && !detail) {
      documentsApi
        .detail(doc.id)
        .then(setDetail)
        .catch((e) => setErreur(e instanceof Error ? e.message : "Erreur inconnue"));
    }
  }, [ouvert, detail, doc.id]);

  async function changerCategorie(categorie: Categorie) {
    setErreur(null);
    setChangement(true);
    try {
      await documentsApi.changerCategorie(doc.id, categorie);
      await apresModification();
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setChangement(false);
    }
  }

  async function supprimer() {
    if (!confirm(`Supprimer « ${doc.nom} » ? L'IA ne s'en servira plus.`)) return;
    setSuppression(true);
    try {
      await documentsApi.supprimer(doc.id);
      await apresSuppression();
    } catch (e) {
      setErreur(e instanceof Error ? e.message : "Erreur inconnue");
      setSuppression(false);
    }
  }

  return (
    <li>
      <button
        type="button"
        onClick={basculer}
        aria-expanded={ouvert}
        className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-fond"
      >
        <Pastille extension={doc.extension} />
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{doc.nom}</span>
          <span className="block text-sm text-texte-doux">
            {taille(doc.taille)} · {date(doc.created_at)}
          </span>
        </span>
        <Statut doc={doc} />
      </button>

      {ouvert && (
        <div className="flex flex-col gap-3 border-t border-bordure bg-fond px-4 py-3">
          {doc.message && <p className="text-sm text-amber-900">{doc.message}</p>}
          <Erreur message={erreur} />
          <Liste
            label="Catégorie"
            id={`categorie-${doc.id}`}
            value={doc.categorie}
            disabled={changement}
            onChange={(e) => changerCategorie(e.target.value as Categorie)}
            options={CATEGORIES}
          />
          {doc.statut === "pret" && (
            <div className="flex flex-col gap-1">
              <p className="text-xs font-semibold text-texte-doux">
                Texte lu par l&apos;IA ({doc.nb_caracteres.toLocaleString("fr-FR")} caractères)
              </p>
              <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-lg border border-bordure bg-white p-3 font-sans text-sm">
                {detail ? detail.apercu : "Chargement…"}
                {detail?.apercu_tronque && "\n…"}
              </pre>
            </div>
          )}
          <div className="flex gap-3">
            <a
              href={documentsApi.urlFichier(doc.id)}
              className="flex min-h-11 flex-1 items-center justify-center rounded-xl border border-slate-300 bg-white text-sm font-semibold"
            >
              Télécharger
            </a>
            <Bouton variante="danger" className="min-h-11 flex-1 text-sm" onClick={supprimer} chargement={suppression}>
              Supprimer
            </Bouton>
          </div>
        </div>
      )}
    </li>
  );
}
