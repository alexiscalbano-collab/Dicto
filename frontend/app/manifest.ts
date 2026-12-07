import type { MetadataRoute } from "next";

// Manifeste de l'application : permet de l'installer sur l'écran d'accueil (Android, iPhone, ordinateur)
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Dicto – devis à la voix",
    short_name: "Dicto",
    description: "Vos devis à la voix, à vos prix.",
    lang: "fr",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#f8fafc",
    theme_color: "#1d4ed8",
    categories: ["business", "productivity"],
    icons: [
      { src: "/icons/icone-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icone-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icone-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Nouveau devis", url: "/dictee", icons: [{ src: "/icons/icone-192.png", sizes: "192x192" }] },
      { name: "Assistant", url: "/assistant", icons: [{ src: "/icons/icone-192.png", sizes: "192x192" }] },
    ],
  };
}
