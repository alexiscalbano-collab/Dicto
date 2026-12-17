#!/usr/bin/env bash
# Vérifie que la dernière sauvegarde se restaure vraiment, sans toucher à la base en service :
# elle est chargée dans une base PostgreSQL jetable, comptée, puis la base jetable est supprimée.
# À lancer une fois par mois (crontab -e) :
#   0 4 1 * * bash ~/dicto/deploiement/tester-restauration.sh >> ~/sauvegardes/journal.txt 2>&1
set -euo pipefail

DOSSIER="${HOME}/sauvegardes"
BASE="$(ls -1t "${DOSSIER}"/base-*.sql.gz 2>/dev/null | head -n 1 || true)"
DOCS="$(ls -1t "${DOSSIER}"/documents-*.tar.gz 2>/dev/null | head -n 1 || true)"
if [ -z "${BASE}" ] || [ -z "${DOCS}" ]; then
  echo "$(date +%F) : ÉCHEC, aucune sauvegarde dans ${DOSSIER}"
  exit 1
fi

NOM="dicto-test-restauration"
docker rm -f "${NOM}" >/dev/null 2>&1 || true
trap 'docker rm -f "${NOM}" >/dev/null 2>&1 || true' EXIT
docker run -d --name "${NOM}" -e POSTGRES_PASSWORD=test -e POSTGRES_USER=dicto -e POSTGRES_DB=dicto \
  pgvector/pgvector:pg17 >/dev/null

for _ in $(seq 1 30); do
  docker exec "${NOM}" pg_isready -U dicto -d dicto >/dev/null 2>&1 && break
  sleep 1
done
sleep 2

gunzip -c "${BASE}" | docker exec -i "${NOM}" psql -q -v ON_ERROR_STOP=1 -U dicto -d dicto >/dev/null

compter() { docker exec "${NOM}" psql -tA -U dicto -d dicto -c "SELECT count(*) FROM $1"; }
COMPTES="$(compter entreprises) entreprises, $(compter utilisateurs) comptes, $(compter devis) devis, $(compter documents) documents"
VERSION="$(docker exec "${NOM}" psql -tA -U dicto -d dicto -c "SELECT version_num FROM alembic_version")"

FICHIERS="$(tar -tzf "${DOCS}" | grep -vc '/$' || true)"

echo "$(date +%F) : restauration OK ($(basename "${BASE}") : ${COMPTES}, schéma ${VERSION} ; $(basename "${DOCS}") : ${FICHIERS} fichiers)"
