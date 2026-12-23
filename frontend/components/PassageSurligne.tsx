"use client";

import { useEffect, useRef } from "react";

// Même analyse que l'API (backend/app/services/embeddings.py)
const MOTS_VIDES = new Set(
  "le la les l de des du d un une et en au aux a par pour sur avec dans ou que qui est ce cette ces son sa ses mon ma mes".split(" "),
);
const MOT = /[\p{L}\p{N}]+(?:[-×][\p{L}\p{N}]+)*/u;

/** Minuscules, sans accents. */
function normaliser(texte: string) {
  return texte
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/×/g, "x"); // « 120×90 » comme « 120x90 »
}

/** Formes d'un mot : « REC-120 » donne aussi « rec » et « 120 », « 120x90 » donne aussi « 120 » et « 90 ». */
function formes(mot: string): string[] {
  const n = normaliser(mot);
  const resultat = [n, ...(n.includes("-") ? n.split("-") : [])];
  for (const m of [...resultat]) {
    const dimension = m.match(/^(\d+)x(\d+)$/);
    if (dimension) resultat.push(dimension[1], dimension[2]);
  }
  return resultat.filter((m) => m && !MOTS_VIDES.has(m));
}

/** Un mot assez parlant pour être surligné : pas « u », « m », « 00 »… */
function parlant(mot: string) {
  return /^\d+$/.test(mot) ? !/^0+$/.test(mot) : mot.length >= 3;
}

function motsDeLaQuestion(question: string): Set<string> {
  return new Set((question.match(new RegExp(MOT, "gu")) ?? []).flatMap(formes).filter(parlant));
}

function correspond(jeton: string, mots: Set<string>) {
  return MOT.test(jeton) && formes(jeton).some((f) => mots.has(f));
}

/** Affiche un passage en surlignant les mots de la question, et fait défiler jusqu'à la ligne la plus utile. */
export function PassageSurligne({ contenu, question }: { contenu: string; question: string }) {
  const boite = useRef<HTMLDivElement>(null);
  const meilleure = useRef<HTMLSpanElement>(null);
  const mots = motsDeLaQuestion(question);

  const lignes = contenu.split("\n").map((ligne) => {
    const jetons = ligne.split(new RegExp(`(${MOT.source})`, "u"));
    const trouves = new Set(jetons.filter((j) => correspond(j, mots)).map(normaliser));
    return { jetons, score: trouves.size };
  });
  const indexMeilleure = lignes.reduce((best, l, i) => (l.score > lignes[best].score ? i : best), 0);

  useEffect(() => {
    if (boite.current && meilleure.current && lignes[indexMeilleure].score > 0) {
      // On s'arrête pile sur la ligne d'avant (contexte), jamais au milieu d'une ligne coupée.
      // La boîte est en position relative : offsetTop est mesuré depuis son haut.
      const avant = meilleure.current.previousElementSibling as HTMLElement | null;
      boite.current.scrollTop = avant ? avant.offsetTop : 0;
    }
  });

  return (
    <div ref={boite} translate="no" className="relative max-h-40 overflow-auto text-sm whitespace-pre-wrap text-encre">
      {lignes.map((l, i) => (
        <span
          key={i}
          ref={i === indexMeilleure ? meilleure : undefined}
          className={`block rounded px-1 ${i === indexMeilleure && l.score > 0 ? "bg-yellow-50 ring-1 ring-yellow-200" : ""}`}
        >
          {l.jetons.map((j, k) =>
            correspond(j, mots) ? (
              <mark key={k} className="rounded bg-yellow-200 px-0.5 font-semibold text-encre">
                {j}
              </mark>
            ) : (
              j
            ),
          )}
          {l.jetons.join("") === "" ? " " : null}
        </span>
      ))}
    </div>
  );
}
