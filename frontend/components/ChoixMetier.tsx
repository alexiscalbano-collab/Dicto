import { LISTE_METIERS } from "@/lib/metiers";

/** Liste « Votre activité » : adapte les exemples, les consignes à l'IA et les mentions des devis. */
export function ChoixMetier() {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="metier" className="text-sm font-semibold">
        Votre activité
      </label>
      <select
        id="metier"
        name="metier"
        required
        defaultValue=""
        className="min-h-13 rounded-xl border border-slate-300 bg-white px-3 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200"
      >
        <option value="" disabled>
          Choisissez…
        </option>
        {LISTE_METIERS.map((m) => (
          <option key={m.valeur} value={m.valeur}>
            {m.libelle}
          </option>
        ))}
      </select>
    </div>
  );
}
