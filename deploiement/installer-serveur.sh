#!/usr/bin/env bash
# Prépare un serveur Ubuntu neuf (Oracle Cloud) : Docker, pare-feu, mises à jour de sécurité automatiques.
# À lancer une seule fois : bash deploiement/installer-serveur.sh
set -euo pipefail

sudo apt-get update
sudo apt-get -y upgrade
sudo apt-get install -y docker.io docker-compose-v2 unattended-upgrades netfilter-persistent
sudo systemctl enable --now docker
sudo usermod -aG docker "${USER}"

# Les images Ubuntu d'Oracle bloquent tout sauf SSH dans le pare-feu de la machine :
# on ouvre 80 (http, pour obtenir le certificat) et 443 (https), en plus de la « Security List » d'Oracle.
for PORT in 80 443; do
  sudo iptables -C INPUT -p tcp --dport "${PORT}" -m state --state NEW -j ACCEPT 2>/dev/null \
    || sudo iptables -I INPUT 5 -p tcp --dport "${PORT}" -m state --state NEW -j ACCEPT
done
sudo iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null || sudo iptables -I INPUT 5 -p udp --dport 443 -j ACCEPT
sudo netfilter-persistent save

# Correctifs de sécurité installés automatiquement
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

echo
echo "Serveur prêt. Déconnectez-vous (exit) puis reconnectez-vous pour utiliser docker sans sudo."
