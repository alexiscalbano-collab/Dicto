"use client";

import { Fragment, createContext, useContext, useEffect, useState } from "react";

import { EVENEMENT, estLangue, langueCourante, type LangueInterface } from "@/lib/i18n/langues";
import { Traducteur, type Dictionnaire } from "@/lib/i18n/traducteur";

/**
 * Traduction de l'interface à l'affichage : les écrans sont écrits en français ; ce composant remplace les textes
 * affichés (et les attributs lisibles : placeholder, aria-label, title, alt) par leur traduction, et suit les
 * changements faits par React. Il ne touche ni aux valeurs des champs, ni à ce qui est marqué translate="no"
 * (contenu saisi par les utilisateurs : clients, lignes de devis, documents…). Un texte absent du dictionnaire
 * reste en français : l'écran ne casse jamais.
 */

const DICTIONNAIRES: Record<Exclude<LangueInterface, "fr">, () => Promise<Dictionnaire>> = {
  en: () => import("@/lib/i18n/dicos/en").then((m) => m.default),
  es: () => import("@/lib/i18n/dicos/es").then((m) => m.default),
  de: () => import("@/lib/i18n/dicos/de").then((m) => m.default),
  it: () => import("@/lib/i18n/dicos/it").then((m) => m.default),
  pt: () => import("@/lib/i18n/dicos/pt").then((m) => m.default),
};

const ATTRIBUTS = ["placeholder", "aria-label", "title", "alt"];
const IGNORES = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "CODE", "PRE"]);

const ContexteLangue = createContext<LangueInterface>("fr");
export const useLangue = () => useContext(ContexteLangue);

type Suivi = { original: string; traduit: string };

class TraductionDuDocument {
  private textes = new WeakMap<Text, Suivi>();
  private attributs = new WeakMap<Element, Map<string, Suivi>>();
  private observateur: MutationObserver;
  private traducteur: Traducteur | null = null;
  private confirmer = window.confirm.bind(window);
  private alerter = window.alert.bind(window);

  constructor() {
    this.observateur = new MutationObserver((mutations) => {
      if (!this.traducteur) return;
      for (const m of mutations) {
        if (m.type === "childList") m.addedNodes.forEach((n) => this.parcourir(n));
        else if (m.type === "characterData") this.texte(m.target as Text);
        else if (m.type === "attributes" && m.attributeName) this.attribut(m.target as Element, m.attributeName);
      }
    });
    window.confirm = (message?: string) => this.confirmer(this.traduireLibre(message));
    window.alert = (message?: string) => this.alerter(this.traduireLibre(message));
  }

  private traduireLibre(message?: string): string {
    return (message && this.traducteur?.traduire(message)) || message || "";
  }

  appliquer(dico: Dictionnaire | null) {
    this.observateur.disconnect();
    this.traducteur = dico ? new Traducteur(dico) : null;
    this.parcourir(document.body, true);
    if (this.traducteur) {
      this.observateur.observe(document.body, {
        subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTS,
      });
    }
  }

  arreter() {
    this.observateur.disconnect();
    window.confirm = this.confirmer;
    window.alert = this.alerter;
  }

  private protege(n: Node): boolean {
    for (let e: Node | null = n.nodeType === Node.ELEMENT_NODE ? n : n.parentNode; e; e = e.parentNode) {
      if (e.nodeType !== Node.ELEMENT_NODE) continue;
      const el = e as Element;
      if (IGNORES.has(el.tagName) || el.getAttribute("translate") === "no" || (el as HTMLElement).isContentEditable) return true;
    }
    return false;
  }

  private parcourir(racine: Node, tout = false) {
    if (racine.nodeType === Node.TEXT_NODE) return this.texte(racine as Text);
    if (racine.nodeType !== Node.ELEMENT_NODE || this.protege(racine)) return;
    const parcours = document.createTreeWalker(racine, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => {
        if (n.nodeType === Node.ELEMENT_NODE) {
          const el = n as Element;
          if (IGNORES.has(el.tagName) || el.getAttribute("translate") === "no") return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    for (let n: Node | null = racine; n; n = parcours.nextNode()) {
      if (n.nodeType === Node.TEXT_NODE) this.texte(n as Text, tout);
      else for (const a of ATTRIBUTS) if ((n as Element).hasAttribute(a)) this.attribut(n as Element, a, tout);
    }
  }

  private texte(t: Text, sansVerif = false) {
    if (t.parentElement?.tagName === "TEXTAREA") return; // son texte est la valeur saisie
    if (!sansVerif && this.protege(t)) return;
    const actuel = t.nodeValue ?? "";
    const suivi = this.textes.get(t);
    const original = suivi && actuel === suivi.traduit ? suivi.original : actuel;
    const traduit = this.traducteur?.traduire(original) ?? original;
    if (traduit !== actuel) t.nodeValue = traduit;
    if (traduit !== original || suivi) this.textes.set(t, { original, traduit });
  }

  private attribut(e: Element, nom: string, sansVerif = false) {
    if (!sansVerif && this.protege(e)) return;
    const actuel = e.getAttribute(nom);
    if (actuel === null) return;
    let suivis = this.attributs.get(e);
    const suivi = suivis?.get(nom);
    const original = suivi && actuel === suivi.traduit ? suivi.original : actuel;
    const traduit = this.traducteur?.traduire(original) ?? original;
    if (traduit !== actuel) e.setAttribute(nom, traduit);
    if (traduit !== original || suivi) {
      if (!suivis) this.attributs.set(e, (suivis = new Map()));
      suivis.set(nom, { original, traduit });
    }
  }
}

export function Traduction({ children }: { children: React.ReactNode }) {
  const [langue, setLangue] = useState<LangueInterface>("fr");
  const [version, setVersion] = useState(0); // change quand l'utilisateur choisit une langue : dates et montants se refont

  useEffect(() => {
    const doc = new TraductionDuDocument();
    let demande = 0;
    const appliquer = async (l: LangueInterface) => {
      const numero = ++demande;
      setLangue(l);
      document.documentElement.lang = l;
      let dico: Dictionnaire | null = null;
      if (l !== "fr") {
        try {
          dico = await DICTIONNAIRES[l]();
        } catch {
          dico = null; // dictionnaire injoignable (hors ligne) : on reste en français
        }
      }
      if (numero !== demande) return; // un autre choix est arrivé entre-temps
      doc.appliquer(dico);
      document.documentElement.removeAttribute("data-traduction");
    };
    const changement = (e: Event) => {
      const l = (e as CustomEvent).detail;
      if (estLangue(l)) {
        setVersion((v) => v + 1);
        appliquer(l);
      }
    };
    appliquer(langueCourante());
    window.addEventListener(EVENEMENT, changement);
    return () => {
      window.removeEventListener(EVENEMENT, changement);
      doc.arreter();
    };
  }, []);

  return (
    <ContexteLangue.Provider value={langue}>
      <Fragment key={version}>{children}</Fragment>
    </ContexteLangue.Provider>
  );
}
