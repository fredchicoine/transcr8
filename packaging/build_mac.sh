#!/usr/bin/env bash
# Compile Transcr8.app et Transcr8.dmg sur un Mac Apple Silicon (M1 à M4).
# Usage : ./packaging/build_mac.sh
# Signature/notarisation (optionnel, recommandé pour distribuer) :
#   export SIGN_ID="Developer ID Application: Captiv8 (XXXXXXXXXX)"
#   export NOTARY_PROFILE="transcr8"   # créé avec : xcrun notarytool store-credentials
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -m)" != "arm64" ]]; then echo "Un Mac Apple Silicon est requis."; exit 1; fi
echo "== 1/5 Environnement"
# uv fournit son propre Python 3.11 : pas besoin de Homebrew, et pas de souci d'ensurepip.
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
if [[ ! -x "$UV" ]]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh
  UV="$HOME/.local/bin/uv"
fi
rm -rf .venv
"$UV" python install 3.11
"$UV" venv --python 3.11 .venv
source .venv/bin/activate
"$UV" pip install -r requirements.txt pyinstaller pytest
echo "== 2/5 Tests"
python -m pytest -q tests

echo "== 3/5 Modèles (téléchargés une seule fois, ~5 Go)"
[[ -d models/whisper-large-v3 && -d models/whisper-large-v3-turbo && -d models/spkrec-ecapa-voxceleb ]] \
  || python packaging/download_models.py
ls models/qwen2.5-*-instruct-4bit/*.safetensors >/dev/null 2>&1 || python packaging/download_models.py --llm
python -c "from pathlib import Path; from transcr8.export.fiche import write_fiche; write_fiche(Path('docs/Fiche_conferencier_Transcr8.pdf'))"
[[ -f packaging/Transcr8.icns ]] || python packaging/make_icon.py || true

echo "== 4/5 Application"
rm -rf build dist
pyinstaller packaging/transcr8.spec --noconfirm
APP="dist/Transcr8.app"

if [[ -n "${SIGN_ID:-}" ]]; then
  codesign --deep --force --options runtime --timestamp \
    --entitlements packaging/entitlements.plist --sign "$SIGN_ID" "$APP"
else
  codesign --deep --force --entitlements packaging/entitlements.plist --sign - "$APP"   # signature locale
fi

echo "== 5/5 Image disque"
VER=$(python -c "import transcr8; print(transcr8.__version__)")
DMG="dist/Transcr8-$VER.dmg"
STAGE=$(mktemp -d)
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp docs/Fiche_conferencier_Transcr8.pdf "$STAGE/"
cp companion/Transcr8-Companion.tgz "$STAGE/" 2>/dev/null || true
hdiutil create -volname "Transcr8" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
rm -rf "$STAGE"

if [[ -n "${SIGN_ID:-}" ]]; then
  codesign --sign "$SIGN_ID" --timestamp "$DMG"
  if [[ -n "${NOTARY_PROFILE:-}" ]]; then
    xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "$DMG"
  fi
fi
echo "Terminé : $DMG"
