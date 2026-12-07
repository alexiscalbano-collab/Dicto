// Service worker de Dicto : volontairement minimal.
// - Les données (/api) ne sont JAMAIS mises en cache : devis, documents et prix restent sur le serveur.
// - Les fichiers statiques de l'appli (/_next/static, icônes) sont gardés pour un démarrage rapide.
// - Sans réseau, une page de navigation affiche « Pas de connexion » au lieu d'une erreur du navigateur.

const VERSION = "dicto-v1";
const HORS_LIGNE = "/hors-ligne";

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.add(HORS_LIGNE)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((cles) => Promise.all(cles.filter((c) => c !== VERSION).map((c) => caches.delete(c)))),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const requete = event.request;
  const url = new URL(requete.url);
  if (requete.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;

  // Pages : toujours le réseau ; la page hors ligne seulement s'il n'y en a pas
  if (requete.mode === "navigate") {
    event.respondWith(fetch(requete).catch(() => caches.match(HORS_LIGNE)));
    return;
  }

  // Fichiers statiques versionnés : le cache d'abord
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(
      caches.match(requete).then(
        (enCache) =>
          enCache ||
          fetch(requete).then((reponse) => {
            if (reponse.ok) {
              const copie = reponse.clone();
              caches.open(VERSION).then((cache) => cache.put(requete, copie));
            }
            return reponse;
          }),
      ),
    );
  }
});
