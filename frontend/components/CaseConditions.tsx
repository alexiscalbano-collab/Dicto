import Link from "next/link";

/** Case à cocher obligatoire avant la création d'un compte. */
export function CaseConditions() {
  return (
    <label className="flex items-start gap-3 text-sm text-texte-doux">
      <input type="checkbox" name="accepte_conditions" required className="mt-0.5 h-5 w-5 shrink-0 accent-primaire" />
      <span>
        J&apos;accepte les{" "}
        <Link href="/conditions" target="_blank" className="font-medium text-primaire underline">
          conditions générales
        </Link>{" "}
        et la{" "}
        <Link href="/confidentialite" target="_blank" className="font-medium text-primaire underline">
          politique de confidentialité
        </Link>
        .
      </span>
    </label>
  );
}
