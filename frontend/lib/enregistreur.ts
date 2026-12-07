// Enregistrement du micro dans le navigateur.
// Chrome / Firefox enregistrent en webm (opus), Safari en mp4 (aac) : l'API accepte les deux.
// Le micro n'est accessible que sur https ou http://localhost.

const FORMATS = ["audio/webm;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg;codecs=opus"];

export class MicroIndisponible extends Error {}

export type Enregistrement = {
  /** Niveau sonore actuel, entre 0 et 1 (pour la jauge). */
  niveau: () => number;
  /** Arrête et renvoie le son enregistré. */
  arreter: () => Promise<Blob>;
  /** Abandonne sans rien garder. */
  annuler: () => void;
};

export async function demarrerEnregistrement(): Promise<Enregistrement> {
  if (typeof window === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    throw new MicroIndisponible(
      window.isSecureContext
        ? "Ce navigateur ne permet pas d'enregistrer. Essayez Safari, Chrome ou Firefox à jour."
        : "Le micro n'est disponible qu'en https (ou sur localhost).",
    );
  }

  let flux: MediaStream;
  try {
    flux = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (e) {
    const nom = e instanceof DOMException ? e.name : "";
    if (nom === "NotAllowedError" || nom === "SecurityError")
      throw new MicroIndisponible("Accès au micro refusé. Autorisez-le dans les réglages du navigateur (icône à gauche de l'adresse).");
    if (nom === "NotFoundError") throw new MicroIndisponible("Aucun micro trouvé sur cet appareil.");
    throw new MicroIndisponible("Impossible d'ouvrir le micro.");
  }

  const mimeType = FORMATS.find((f) => MediaRecorder.isTypeSupported(f));
  const enregistreur = new MediaRecorder(flux, mimeType ? { mimeType, audioBitsPerSecond: 64000 } : undefined);
  const morceaux: Blob[] = [];
  enregistreur.ondataavailable = (e) => e.data.size > 0 && morceaux.push(e.data);

  // Jauge de niveau sonore
  const Contexte = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const contexte = new Contexte();
  const analyseur = contexte.createAnalyser();
  analyseur.fftSize = 512;
  contexte.createMediaStreamSource(flux).connect(analyseur);
  const echantillons = new Uint8Array(analyseur.fftSize);

  const liberer = () => {
    flux.getTracks().forEach((piste) => piste.stop());
    contexte.close().catch(() => {});
  };

  enregistreur.start(1000);

  return {
    niveau() {
      analyseur.getByteTimeDomainData(echantillons);
      let somme = 0;
      for (const v of echantillons) somme += ((v - 128) / 128) ** 2;
      return Math.min(1, Math.sqrt(somme / echantillons.length) * 4);
    },
    arreter() {
      return new Promise((resolve) => {
        enregistreur.onstop = () => {
          liberer();
          resolve(new Blob(morceaux, { type: (enregistreur.mimeType || mimeType || "audio/webm").split(";")[0] }));
        };
        enregistreur.stop();
      });
    },
    annuler() {
      enregistreur.onstop = liberer;
      if (enregistreur.state !== "inactive") enregistreur.stop();
      else liberer();
    },
  };
}
