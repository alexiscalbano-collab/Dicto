#!/usr/bin/env bash
# Crée le fichier .env du serveur : secrets générés ici, clés tapées ici.
# Rien n'est affiché à l'écran ni envoyé ailleurs.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  echo "Un fichier .env existe déjà : rien n'est modifié."
  echo "Pour le refaire : mv .env .env.ancien puis relancez ce script."
  exit 1
fi

read -r -p "Adresse du site (ex. dicto.duckdns.org) : " DOMAINE
read -r -s -p "Clé API Groq (gsk_..., invisible pendant la saisie) : " GROQ_API_KEY; echo
read -r -p "Brevo, identifiant SMTP « Login » (vide = plus tard) : " SMTP_UTILISATEUR
SMTP_MOT_DE_PASSE=""
SMTP_EXPEDITEUR=""
if [ -n "${SMTP_UTILISATEUR}" ]; then
  read -r -s -p "Brevo, clé SMTP (invisible pendant la saisie) : " SMTP_MOT_DE_PASSE; echo
  read -r -p "Adresse d'expédition validée chez Brevo : " EXPEDITEUR
  SMTP_EXPEDITEUR="Dicto <${EXPEDITEUR}>"
fi

# Échappe les caractères spéciaux pour sed (& | \)
esc() { printf '%s' "$1" | sed 's/[&|\\]/\\&/g'; }
DOMAINE="$(esc "${DOMAINE}")"
GROQ_API_KEY="$(esc "${GROQ_API_KEY}")"
SMTP_UTILISATEUR="$(esc "${SMTP_UTILISATEUR}")"
SMTP_MOT_DE_PASSE="$(esc "${SMTP_MOT_DE_PASSE}")"
SMTP_EXPEDITEUR="$(esc "${SMTP_EXPEDITEUR}")"

umask 077
sed \
  -e "s|^DOMAINE=.*|DOMAINE=${DOMAINE}|" \
  -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(openssl rand -hex 32)|" \
  -e "s|^DATA_ENCRYPTION_KEY=.*|DATA_ENCRYPTION_KEY=$(openssl rand -base64 32 | tr '+/' '-_')|" \
  -e "s|^GROQ_API_KEY=.*|GROQ_API_KEY=${GROQ_API_KEY}|" \
  -e "s|^SMTP_UTILISATEUR=.*|SMTP_UTILISATEUR=${SMTP_UTILISATEUR}|" \
  -e "s|^SMTP_MOT_DE_PASSE=.*|SMTP_MOT_DE_PASSE=${SMTP_MOT_DE_PASSE}|" \
  -e "s|^SMTP_EXPEDITEUR=.*|SMTP_EXPEDITEUR=${SMTP_EXPEDITEUR}|" \
  deploiement/env.production.exemple > .env

echo "Fichier .env créé (lisible par vous seul)."
echo "Gardez une copie de DATA_ENCRYPTION_KEY en lieu sûr : sans elle, la double authentification des comptes est perdue."
