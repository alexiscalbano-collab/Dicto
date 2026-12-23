import type { Metadata, Viewport } from "next";
import { Pret } from "@/components/Pret";
import { ServiceWorker } from "@/components/ServiceWorker";
import { Traduction } from "@/components/Traduction";
import { SCRIPT_AVANT_AFFICHAGE } from "@/lib/i18n/langues";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dicto",
  description: "Vos devis à la voix, à vos prix.",
  applicationName: "Dicto",
  // iPhone : ouverture en plein écran depuis l'écran d'accueil
  appleWebApp: { capable: true, title: "Dicto", statusBarStyle: "default" },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1d4ed8",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: SCRIPT_AVANT_AFFICHAGE }} />
      </head>
      <body className="min-h-screen font-sans">
        <Traduction>{children}</Traduction>
        <ServiceWorker />
        <Pret />
      </body>
    </html>
  );
}
