import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

/**
 * Parcours de bout en bout dans un vrai navigateur : l'API (base SQLite jetable) et le front (déjà construit
 * par `npm run build`) sont lancés automatiquement.
 * Lancer : npm run build && npm run e2e   (PYTHON = chemin de l'interpréteur Python de l'API, « python3 » par défaut)
 */
const PYTHON = process.env.PYTHON ?? "python3";
const RESULTATS = path.resolve(__dirname, "e2e-resultats");
export const JOURNAL_API = path.join(RESULTATS, "api.log");

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e-resultats/traces",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    locale: "fr-FR",
    trace: "retain-on-failure",
    serviceWorkers: "block", // le cache hors ligne ne doit pas fausser les tests
    ...devices["Pixel 7"],
  },
  webServer: [
    {
      // E-mails en mode dev : ils s'écrivent dans le journal de l'API, où les tests lisent les liens
      command: `rm -f "${RESULTATS}/e2e.db" && mkdir -p "${RESULTATS}" && ${PYTHON} -m uvicorn app.main:app --port 8001 > "${JOURNAL_API}" 2>&1`,
      cwd: path.resolve(__dirname, "../backend"),
      url: "http://localhost:8001/health",
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        DATABASE_URL: `sqlite:///${RESULTATS}/e2e.db`,
        JWT_SECRET: "secret-des-tests-e2e-0123456789abcdef",
        DATA_ENCRYPTION_KEY: "ZmDfcTF7_60GrrY167zsiPd67pEvs0aGOv2oasOM1Pg=",
        EMBEDDINGS_FOURNISSEUR: "mots_cles",
        SMTP_HOST: "",
        RELANCES_ACTIVES: "false",
        PYTHONUNBUFFERED: "1",
      },
    },
    {
      command: "npx next start -p 3000",
      url: "http://localhost:3000/connexion",
      reuseExistingServer: false,
      timeout: 60_000,
      env: { NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
