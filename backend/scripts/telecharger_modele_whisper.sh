#!/usr/bin/env bash
# Télécharge le modèle Whisper utilisé par whisper.cpp pour la dictée.
# Usage : ./scripts/telecharger_modele_whisper.sh [large-v3-turbo|small|medium]
# Par défaut large-v3-turbo (~1,6 Go, le meilleur rapport qualité/vitesse en français).
set -euo pipefail

MODELE="${1:-large-v3-turbo}"
case "${MODELE}" in
  large-v3-turbo|small|medium) ;;
  *) echo "Modèle inconnu : ${MODELE} (choix : large-v3-turbo, small, medium)" >&2; exit 1 ;;
esac

DOSSIER="$(cd "$(dirname "$0")/.." && pwd)/modeles"
FICHIER="${DOSSIER}/ggml-${MODELE}.bin"
mkdir -p "${DOSSIER}"

if [ -f "${FICHIER}" ]; then
  echo "Déjà présent : ${FICHIER}"
  exit 0
fi

echo "Téléchargement de ggml-${MODELE}.bin dans ${DOSSIER}..."
curl -L --fail --progress-bar -o "${FICHIER}.partiel" \
  "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-${MODELE}.bin"
mv "${FICHIER}.partiel" "${FICHIER}"
echo "OK : ${FICHIER}"
[ "${MODELE}" = "large-v3-turbo" ] || echo "Pensez à mettre WHISPER_MODELE=modeles/ggml-${MODELE}.bin dans le .env"
