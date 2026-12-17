#!/usr/bin/env bash
# Prépare un serveur Ubuntu neuf (VPS OVH ou autre) : Docker, pare-feu, mises à jour de sécurité automatiques.
# À lancer une seule fois : bash deploiement/installer-serveur.sh
set -euo pipefail

sudo apt-get update
sudo apt-get -y upgrade
sudo apt-get install -y docker.io docker-compose-v2 unattended-upgrades ufw
sudo systemctl enable --now docker
sudo usermod -aG docker "${USER}"

# Pare-feu : tout est fermé sauf SSH, http (pour obtenir le certificat) et https.
# La base et l'API ne sont jamais exposées : seul le conteneur Caddy publie des ports.
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable

# Correctifs de sécurité installés automatiquement
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

echo
echo "Serveur prêt. Déconnectez-vous (exit) puis reconnectez-vous pour utiliser docker sans sudo."
