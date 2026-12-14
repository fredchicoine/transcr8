#!/bin/bash
# Désinstaller Transcr8 — Captiv8
# Retire l'application, Python et les modèles installés pour Transcr8.
# Vos sessions enregistrées (Documents/Transcr8) ne sont JAMAIS supprimées.
set -uo pipefail
SUPPORT="$HOME/Library/Application Support/Transcr8"

echo
echo "Désinstallation de Transcr8"
echo "Vos sessions dans Documents/Transcr8 seront conservées."
echo
read -r -p "Continuer ? (o/n) " ans
[[ "$ans" =~ ^[oOyY] ]] || exit 0

pkill -f "python -m transcr8" 2>/dev/null || true
rm -rf "/Applications/Transcr8.app" "$HOME/Applications/Transcr8.app"
rm -rf "$SUPPORT/runtime"
echo "✔ Application, bibliothèques et modèles retirés."

echo
echo "Le « cerveau » contient les voix enregistrées, les lexiques et les corrections."
read -r -p "Supprimer aussi le cerveau et les réglages ? (o/n) " ans
if [[ "$ans" =~ ^[oOyY] ]]; then
  rm -rf "$SUPPORT"
  echo "✔ Cerveau et réglages supprimés (empreintes vocales effacées)."
else
  echo "Cerveau conservé dans : $SUPPORT"
fi
echo
read -r -p "Terminé. Appuyez sur Entrée pour fermer…" _ || true
