"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { BarreNavigation } from "@/components/BarreNavigation";
import { PassageSurligne } from "@/components/PassageSurligne";
import { Protege } from "@/components/Protege";
import { Bouton, Erreur } from "@/components/ui";
import { assistantApi, type ReponseAssistant } from "@/lib/api";

const EXEMPLES = [
  "Quel est mon prix pour un receveur 120 par 90 ?",
  "Combien je facture la pose d'une paroi de douche ?",
  "Quelles sont mes conditions de paiement ?",
];

type Echange = { id: number; question: string; reponse?: ReponseAssistant; erreur?: string };

export default function Assistant() {
  return (
    <Protege>
      {() => (
        <>
          <main className="mx-auto flex max-w-md flex-col gap-5 p-5 pb-52">
            <header>
              <h1 className="text-2xl font-bold">Assistant</h1>
              <p className="text-sm text-texte-doux">Posez une question : la réponse vient uniquement de vos documents.</p>
            </header>
            <Conversation />
          </main>
          <BarreNavigation />
        </>
      )}
    </Protege>
  );
}

function Conversation() {
  const [echanges, setEchanges] = useState<Echange[]>([]);
  const [question, setQuestion] = useState("");
  const [enCours, setEnCours] = useState(false);
  const fin = useRef<HTMLDivElement>(null);
  const champ = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    fin.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [echanges]);

  // Identifiant de chaque échange (Date.now() serait recalculé à chaque rendu)
  const prochainId = useRef(0);

  async function poser(texte: string) {
    const q = texte.trim();
    if (q.length < 3 || enCours) return;
    const id = ++prochainId.current;
    setEchanges((e) => [...e, { id, question: q }]);
    setQuestion("");
    setEnCours(true);
    try {
      const reponse = await assistantApi.demander(q);
      setEchanges((e) => e.map((x) => (x.id === id ? { ...x, reponse } : x)));
    } catch (err) {
      const erreur = err instanceof Error ? err.message : "L'assistant n'a pas pu répondre.";
      setEchanges((e) => e.map((x) => (x.id === id ? { ...x, erreur } : x)));
    } finally {
      setEnCours(false);
      champ.current?.focus();
    }
  }

  return (
    <>
      {echanges.length === 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold text-texte-doux">Par exemple</h2>
          {EXEMPLES.map((ex) => (
            <button
              key={ex}
              onClick={() => poser(ex)}
              className="min-h-12 rounded-2xl border border-bordure bg-white px-4 py-3 text-left text-sm hover:bg-slate-50"
            >
              {ex}
            </button>
          ))}
        </section>
      )}

      <ol className="flex flex-col gap-4" aria-live="polite">
        {echanges.map((e) => (
          <li key={e.id} className="flex flex-col gap-2">
            <p className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-primaire px-4 py-2.5 text-white"><span translate="no">{e.question}</span></p>
            {!e.reponse && !e.erreur && (
              <p role="status" className="flex items-center gap-2 self-start rounded-2xl border border-bordure bg-white px-4 py-3 text-sm text-texte-doux">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-blue-100 border-t-primaire" aria-hidden="true" />
                Je cherche dans vos documents…
              </p>
            )}
            {e.erreur && (
              <div className="self-stretch">
                <Erreur message={e.erreur} />
              </div>
            )}
            {e.reponse && <Reponse r={e.reponse} question={e.question} />}
          </li>
        ))}
      </ol>
      <div ref={fin} />

      {/* Zone de saisie, au-dessus de la barre de navigation */}
      <form
        onSubmit={(ev) => {
          ev.preventDefault();
          poser(question);
        }}
        className="fixed inset-x-0 bottom-[4.5rem] z-10 border-t border-bordure bg-white/95 backdrop-blur"
      >
        <div className="mx-auto flex max-w-md items-end gap-2 px-5 py-3">
          <label htmlFor="question" className="sr-only">
            Votre question
          </label>
          <textarea
            id="question"
            ref={champ}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                poser(question);
              }
            }}
            rows={1}
            maxLength={500}
            placeholder="Votre question…"
            className="max-h-32 min-h-12 flex-1 resize-none rounded-xl border border-slate-300 bg-white px-3.5 py-3 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
          />
          <Bouton type="submit" chargement={enCours} disabled={question.trim().length < 3} className="min-h-12 px-5">
            Envoyer
          </Bouton>
        </div>
      </form>
    </>
  );
}

/** Mots à surligner dans une source : ceux de la question et les montants de la réponse. */
function aSurligner(question: string, reponse: string) {
  const montants = reponse.match(/\d+(?:[.,]\d+)?/g)?.filter((n) => !/^0+$/.test(n)) ?? [];
  return `${question} ${montants.join(" ")}`;
}

function Reponse({ r, question }: { r: ReponseAssistant; question: string }) {
  const [ouverte, setOuverte] = useState<number | null>(null);
  return (
    <div className="flex max-w-[92%] flex-col gap-2 self-start rounded-2xl rounded-bl-md border border-bordure bg-white px-4 py-3">
      <p className="whitespace-pre-line"><span translate="no">{r.reponse}</span></p>
      {!r.trouve && (
        <Link href="/documents" className="text-sm font-semibold text-primaire underline">
          Ajouter un document
        </Link>
      )}
      {r.trouve && !r.verifie && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <strong>À vérifier :</strong> un chiffre de cette réponse n&apos;a pas été retrouvé dans les sources. Ouvrez-les avant de vous en servir.
        </p>
      )}
      {r.sources.length > 0 && (
        <div className="flex flex-col gap-1.5 border-t border-bordure pt-2">
          <p className="text-xs font-semibold text-texte-doux">{r.sources.length > 1 ? "Sources" : "Source"}</p>
          {r.sources.map((s, i) => (
            <div key={`${s.document_id}-${i}`} className="flex flex-col gap-1.5">
              <button
                onClick={() => setOuverte(ouverte === i ? null : i)}
                aria-expanded={ouverte === i}
                className="self-start text-left text-sm font-semibold text-primaire underline"
              >
                <span translate="no">{s.nom}</span>
                {s.contexte && s.contexte !== s.nom ? ` · ${s.contexte.split(" · ").filter((x) => x !== s.nom).join(" · ")}` : ""}
              </button>
              {ouverte === i && <PassageSurligne contenu={s.extrait} question={aSurligner(question, r.reponse)} />}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
