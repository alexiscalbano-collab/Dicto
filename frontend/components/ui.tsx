import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

export function Logo({ grand = false }: { grand?: boolean }) {
  return (
    <span
      className={`flex items-center justify-center rounded-lg bg-primaire font-bold text-white ${grand ? "h-14 w-14 text-2xl rounded-2xl" : "h-8 w-8"}`}
    >
      D
    </span>
  );
}

type ChampProps = InputHTMLAttributes<HTMLInputElement> & { label: string; aide?: ReactNode; action?: ReactNode };

export function Champ({ label, aide, action, id, className = "", ...props }: ChampProps) {
  const champId = id ?? props.name;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between">
        <label htmlFor={champId} className="text-sm font-semibold">
          {label}
        </label>
        {action}
      </div>
      <input
        id={champId}
        className={`min-h-13 rounded-xl border border-slate-300 bg-white px-3.5 text-base outline-none focus:border-primaire focus:ring-2 focus:ring-blue-200 ${className}`}
        {...props}
      />
      {aide && <p className="text-sm text-texte-doux">{aide}</p>}
    </div>
  );
}

type BoutonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variante?: "primaire" | "secondaire" | "danger"; chargement?: boolean };

export function Bouton({ variante = "primaire", chargement, disabled, className = "", children, ...props }: BoutonProps) {
  const styles = {
    primaire: "bg-primaire text-white hover:bg-primaire-fonce",
    secondaire: "border border-slate-300 bg-white text-encre hover:bg-slate-50",
    danger: "border border-red-300 bg-white text-red-700 hover:bg-red-50",
  }[variante];
  return (
    <button
      disabled={disabled || chargement}
      className={`flex min-h-13 items-center justify-center rounded-xl px-4 font-semibold disabled:opacity-60 ${styles} ${className}`}
      {...props}
    >
      {chargement ? "Patientez…" : children}
    </button>
  );
}

export function Erreur({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-800">
      {message}
    </p>
  );
}

export function Carte({ titre, children }: { titre?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      {titre && <h2 className="text-sm font-semibold text-texte-doux">{titre}</h2>}
      <div className="flex flex-col gap-4 rounded-2xl border border-bordure bg-white p-4">{children}</div>
    </section>
  );
}

/** Champ pour le code à 6 chiffres de l'appli d'authentification. */
export function ChampCode(props: Omit<ChampProps, "label"> & { label?: string }) {
  return (
    <Champ
      label={props.label ?? "Code à 6 chiffres"}
      name="code"
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern="\d{6}"
      maxLength={6}
      required
      className="text-center text-2xl font-semibold tracking-[0.5em]"
      {...props}
    />
  );
}
