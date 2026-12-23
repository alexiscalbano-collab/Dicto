"use client";

import { useLangue } from "@/components/Traduction";

/** Pages légales : elles n'existent qu'en français, et c'est cette version qui fait foi. */
export function NoteLegale() {
  const langue = useLangue();
  if (langue === "fr") return null;
  return (
    <p role="note" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
      Ce document n&apos;existe qu&apos;en français ; seule la version française fait foi.
    </p>
  );
}
