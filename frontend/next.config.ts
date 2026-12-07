import type { NextConfig } from "next";

// Adresse de l'API FastAPI, utilisée uniquement côté serveur Next.js
const API_URL = process.env.API_URL ?? "http://localhost:8001";

const nextConfig: NextConfig = {
  // Le dossier du projet est la racine (évite que Next remonte jusqu'à ~/package-lock.json)
  turbopack: { root: process.cwd() },

  // Le navigateur appelle /api/... sur le même site (localhost:3000),
  // et Next.js transmet à l'API. Résultat : le cookie de session est "first-party",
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
    ];
  },
};

export default nextConfig;
