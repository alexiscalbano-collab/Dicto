import Link from "next/link";

/** Bascule entre la liste des devis et celle des factures. */
export function OngletsDevis({ actif }: { actif: "devis" | "factures" }) {
  const onglets = [
    { cle: "devis", href: "/devis", libelle: "Devis" },
    { cle: "factures", href: "/factures", libelle: "Factures" },
  ] as const;
  return (
    <nav className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm font-semibold">
      {onglets.map((o) => (
        <Link
          key={o.cle}
          href={o.href}
          aria-current={actif === o.cle ? "page" : undefined}
          className={`flex min-h-10 items-center justify-center rounded-lg ${actif === o.cle ? "bg-white text-encre shadow-sm" : "text-texte-doux"}`}
        >
          {o.libelle}
        </Link>
      ))}
    </nav>
  );
}
