import type { NextConfig } from "next";

// Adresse de l'API FastAPI, utilisée uniquement côté serveur Next.js
const API_URL = process.env.API_URL ?? "http://localhost:8001";

const nextConfig: NextConfig = {
  // Serveur autonome pour l'image Docker de production (frontend/Dockerfile)
  output: "standalone",

  // Le dossier du projet est la racine (évite que Next remonte jusqu'à ~/package-lock.json)
  turbopack: { root: process.cwd() },

  // Délai du proxy /api vers FastAPI (30 s par défaut) : la rédaction d'un devis par un
  // modèle local peut prendre plus d'une minute sur un portable.
  experimental: { proxyTimeout: 5 * 60 * 1000 },

  // Le navigateur appelle /api/... sur le même site (localhost:3000),
  // et Next.js transmet à l'API. En production, c'est Caddy qui envoie /api/ à l'API (deploiement/Caddyfile). Résultat : le cookie de session est "first-party",
  // accepté par tous les navigateurs (Safari compris), et pas besoin de CORS.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },

  async headers() {
    // En-têtes de sécurité de base
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
      {
        // Le service worker doit toujours être relu, sinon une ancienne version resterait active
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Content-Type", value: "application/javascript; charset=utf-8" },
        ],
      },
    ];
  },
};

export default nextConfig;
