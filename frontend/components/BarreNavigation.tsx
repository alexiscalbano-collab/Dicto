"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const liens = [
  {
    href: "/",
    label: "Accueil",
    icone: <path d="M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z" />,
  },
  {
    href: "/devis",
    label: "Devis",
    icone: (
      <>
        <rect x="5" y="3" width="14" height="18" rx="1" />
        <path d="M9 8h6M9 12h6M9 16h3" />
      </>
    ),
  },
  {
    href: "/documents",
    label: "Documents",
    icone: (
      <>
        <path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z" />
        <path d="M14 3v5h5" />
      </>
    ),
  },
  {
    href: "/assistant",
    label: "Assistant",
    icone: <path d="M4 5h16v11H9l-5 4z" />,
  },
  {
    href: "/securite",
    label: "Compte",
    icone: (
      <>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" />
      </>
    ),
  },
];

/** Barre de navigation fixée en bas de l'écran (pensée pour le téléphone). */
export function BarreNavigation() {
  const actif = usePathname();
  return (
    <nav aria-label="Navigation principale" className="fixed inset-x-0 bottom-0 z-10 border-t border-bordure bg-white">
      <ul className="mx-auto flex max-w-md justify-around pb-[max(env(safe-area-inset-bottom),0.5rem)] pt-2">
        {liens.map((l) => {
          const courant =
            l.href === "/" ? actif === "/" : actif.startsWith(l.href) || (l.href === "/devis" && actif.startsWith("/factures"));
          return (
            <li key={l.href}>
              <Link
                href={l.href}
                aria-current={courant ? "page" : undefined}
                className={`flex min-h-12 min-w-14 flex-col items-center justify-center gap-1 text-xs ${courant ? "font-semibold text-primaire" : "font-medium text-texte-doux"}`}
              >
                <svg
                  width="24"
                  height="24"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  {l.icone}
                </svg>
                {l.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
