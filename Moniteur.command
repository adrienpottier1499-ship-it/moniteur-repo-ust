#!/bin/zsh
# Moniteur repo UST : double-cliquer sur ce fichier dans le Finder pour lancer
# la routine du matin (données, calculs, bulletin, page HTML qui s'ouvre).
cd "$(dirname "$0")"
python3 lancer.py
echo ""
echo "Tu peux fermer cette fenêtre."
