/** Traduction d'un texte d'interface à partir d'un dictionnaire { texte français : traduction }.
 *  Les clés peuvent contenir des emplacements {0}, {1}… (« {0} lignes à revoir ») : la partie variable est reprise
 *  telle quelle dans la traduction. Un texte absent du dictionnaire reste en français. */
export type Dictionnaire = Record<string, string>;

type Modele = { regex: RegExp; cible: string };

export class Traducteur {
  private exacts = new Map<string, string>();
  private modeles: Modele[] = [];

  constructor(dico: Dictionnaire) {
    for (const [source, cible] of Object.entries(dico)) {
      const cle = normaliser(source);
      if (/\{\d+\}/.test(cle)) {
        const motif = cle
          .split(/(\{\d+\})/)
          .map((morceau) => (/^\{\d+\}$/.test(morceau) ? `(?<g${morceau.slice(1, -1)}>.+?)` : echapper(morceau)))
          .join("");
        this.modeles.push({ regex: new RegExp(`^${motif}$`, "s"), cible });
      } else {
        this.exacts.set(cle, cible);
      }
    }
    // Les modèles les plus précis (le plus de texte fixe) d'abord
    this.modeles.sort((a, b) => b.regex.source.length - a.regex.source.length);
  }

  /** Partie variable : traduite si c'est un texte connu, ou une liste de textes connus (« a, b ; c »). */
  private partie(valeur: string): string {
    const v = normaliser(valeur);
    const exact = this.exacts.get(v);
    if (exact !== undefined) return exact;
    if (!/[,;]/.test(v)) return valeur;
    return v.replace(/[^,;]+/g, (morceau) => {
      const t = this.exacts.get(normaliser(morceau));
      return t === undefined ? morceau : morceau.replace(normaliser(morceau), t);
    });
  }

  /** Traduction du texte (espaces de début et de fin conservés), ou null s'il n'est pas dans le dictionnaire. */
  traduire(texte: string): string | null {
    const coeur = normaliser(texte);
    if (!coeur || !/\p{L}/u.test(coeur)) return null;
    let cible = this.exacts.get(coeur);
    if (cible === undefined) {
      for (const m of this.modeles) {
        const r = m.regex.exec(coeur);
        if (r) {
          const groupes = r.groups ?? {};
          // une partie variable peut elle-même être un texte connu (« Payée » dans « Statut : {0} »)
          cible = m.cible.replace(/\{(\d+)\}/g, (_, n) => this.partie(groupes[`g${n}`] ?? ""));
          break;
        }
      }
    }
    if (cible === undefined) return null;
    const debut = texte.match(/^\s*/)?.[0] ?? "";
    const fin = texte.match(/\s*$/)?.[0] ?? "";
    return debut + cible + fin;
  }
}

export function normaliser(texte: string): string {
  return texte.replace(/[\s\u00a0\u202f]+/g, " ").trim();
}

function echapper(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
