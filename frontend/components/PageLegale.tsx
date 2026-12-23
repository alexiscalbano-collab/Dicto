import Link from "next/link";

import { NoteLegale } from "@/components/NoteLegale";
import { Logo } from "@/components/ui";
import { A_COMPLETER, DATE_MISE_A_JOUR } from "@/lib/legal";

/** Valeur d'une information légale ; en orange tant qu'elle n'est pas complétée. */
export function Info({ v }: { v: string }) {
  return A_COMPLETER.test(v) ? <mark className="rounded bg-amber-100 px-1 text-amber-900">{v}</mark> : <>{v}</>;
}

export function PageLegale({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 bg-white px-6 py-10">
      <Link href="/" className="flex items-center gap-2 self-start">
        <Logo />
        <span className="font-semibold">Dicto</span>
      </Link>
      <div>
        <h1 className="text-2xl font-bold">{titre}</h1>
        <p className="text-sm text-texte-doux">Dernière mise à jour : {DATE_MISE_A_JOUR}</p>
      </div>
      <NoteLegale />
      <div className="texte-legal flex flex-col gap-4 leading-relaxed" translate="no">{children}</div>
      <LiensLegaux />
    </main>
  );
}

export function LiensLegaux() {
  const liens = [
    ["/mentions-legales", "Mentions légales"],
    ["/conditions", "Conditions générales"],
    ["/confidentialite", "Confidentialité"],
    ["/sous-traitance", "Sous-traitance des données"],
  ];
  return (
    <nav className="flex flex-wrap justify-center gap-x-4 gap-y-1 border-t border-bordure pt-4 text-xs text-texte-doux">
      {liens.map(([href, libelle]) => (
        <Link key={href} href={href} className="underline-offset-2 hover:underline">
          {libelle}
        </Link>
      ))}
    </nav>
  );
}
