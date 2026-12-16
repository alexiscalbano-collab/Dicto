import { Logo } from "@/components/ui";

// Affichée par le service worker quand le téléphone n'a pas de réseau
export default function HorsLigne() {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
      <Logo grand />
      <h1 className="text-2xl font-bold">Pas de connexion</h1>
      <p className="text-texte-doux">
        Dicto a besoin d&apos;internet pour vos devis et vos documents. Vérifiez le réseau, puis réessayez.
      </p>
      {/* Lien classique voulu : un rechargement complet, pas une navigation qui demande le réseau */}
      {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
      <a href="/" className="flex min-h-12 items-center rounded-xl bg-primaire px-6 font-semibold text-white">
        Réessayer
      </a>
    </main>
  );
}
