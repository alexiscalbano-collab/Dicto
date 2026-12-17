"use client";

import { useEffect } from "react";

/** Marque la page comme prête (React a pris la main) : les tests de bout en bout attendent ce signal
 *  avant de remplir un formulaire, sinon un clic trop rapide envoie le formulaire sans JavaScript. */
export function Pret() {
  useEffect(() => {
    document.documentElement.dataset.pret = "1";
  }, []);
  return null;
}
