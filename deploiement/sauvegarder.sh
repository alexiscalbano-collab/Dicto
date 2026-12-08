#!/usr/bin/env bash
# Sauvegarde de la base et des documents dans ~/sauvegardes (les 14 dernières sont gardées).
# Tous les jours à 3 h : crontab -e, puis ajouter la ligne
#   0 3 * * * bash ~/dicto/deploiement/sauvegarder.sh >> ~/sauvegardes/journal.txt 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."

DOSSIER="${HOME}/sauvegardes"
DATE="$(date +%Y-%m-%d_%H%M)"
mkdir -p "${DOSSIER}"
chmod 700 "${DOSSIER}"

docker compose -f docker-compose.prod.yml exec -T db pg_dump -U dicto -d dicto --no-owner \
  | gzip > "${DOSSIER}/base-${DATE}.sql.gz"
docker compose -f docker-compose.prod.yml exec -T backend tar -czf - -C /app uploads \
  > "${DOSSIER}/documents-${DATE}.tar.gz"

ls -1t "${DOSSIER}"/base-*.sql.gz | tail -n +15 | xargs -r rm --
ls -1t "${DOSSIER}"/documents-*.tar.gz | tail -n +15 | xargs -r rm --
echo "${DATE} : sauvegarde faite"
