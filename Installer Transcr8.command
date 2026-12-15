#!/bin/bash
# ============================================================================
#  Installer Transcr8 — Captiv8
#  Double-cliquez sur ce fichier. Il installe tout ce qu'il faut :
#    Python, les bibliothèques, les modèles de transcription (~5 Go),
#    puis crée l'application Transcr8 dans le dossier Applications.
#  Internet est requis pendant l'installation seulement.
#  Relancer ce fichier plus tard = mise à jour (les modèles ne sont pas retéléchargés).
# ============================================================================
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
SUPPORT="$HOME/Library/Application Support/Transcr8"
RUNTIME="$SUPPORT/runtime"
APPCODE="$RUNTIME/app"
VENV="$RUNTIME/venv"
LOG="$SUPPORT/installation.log"
UV="$HOME/.local/bin/uv"

R=$'\033[31m'; G=$'\033[32m'; B=$'\033[1m'; N=$'\033[0m'
step() { echo; echo "${B}== $1${N}"; }
ok()   { echo "${G}✔ $1${N}"; }
fail() {
  echo; echo "${R}✖ $1${N}"
  echo "Détails dans : $LOG"
  echo "Envoyez ce fichier à Captiv8 si le problème persiste."
  read -r -p "Appuyez sur Entrée pour fermer…" _ || true
  exit 1
}
trap 'fail "L’installation s’est arrêtée de façon inattendue (ligne $LINENO)."' ERR

mkdir -p "$SUPPORT"
exec > >(tee -a "$LOG") 2>&1
clear || true
cat <<'EOF'

   ████████╗██████╗  █████╗ ███╗   ██╗███████╗ ██████╗██████╗  █████╗
      ██╔══╝██╔══██╗██╔══██╗████╗  ██║██╔════╝██╔════╝██╔══██╗██╔══██╗
      ██║   ██████╔╝███████║██╔██╗ ██║███████╗██║     ██████╔╝╚█████╔╝
      ██║   ██╔══██╗██╔══██║██║╚██╗██║╚════██║██║     ██╔══██╗██╔══██╗
      ██║   ██║  ██║██║  ██║██║ ╚████║███████║╚██████╗██║  ██║╚█████╔╝
      ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝╚══════╝ ╚═════╝╚═╝  ╚═╝ ╚════╝
                         Installation — Captiv8
EOF
echo "Journal : $LOG"
date

# ---------------------------------------------------------------- 1. Vérifications
step "1/7  Vérification de l'ordinateur"
[[ "$(uname -s)" == "Darwin" ]] || fail "Ce programme s'installe sur un Mac."
[[ "$(uname -m)" == "arm64" ]] || fail "Un Mac à puce Apple (M1, M2, M3 ou M4) est requis."
MACOS=$(sw_vers -productVersion)
[[ "${MACOS%%.*}" -ge 13 ]] || fail "macOS 13 (Ventura) ou plus récent est requis (vous avez $MACOS)."
[[ -f "$SRC/transcr8/__init__.py" ]] || fail "Ce fichier doit rester dans le dossier Transcr8 (avec le dossier « transcr8 »)."
FREE_GB=$(df -g "$HOME" | awk 'NR==2 {print $4}')
NEED_GB=17   # dont ~5 Go pour le modèle de résumé et de traduction
[[ -d "$APPCODE/models/whisper-large-v3" ]] && NEED_GB=8
[[ "$FREE_GB" -ge "$NEED_GB" ]] || fail "Espace disque insuffisant : $FREE_GB Go libres, $NEED_GB Go requis."
MEM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
ok "macOS $MACOS · puce Apple · ${MEM_GB} Go de mémoire · ${FREE_GB} Go libres"
[[ "$MEM_GB" -ge 16 ]] || echo "  (Note : 16 Go de mémoire sont recommandés ; avec ${MEM_GB} Go, le texte en direct aura plus de délai.)"
curl -fsS --max-time 10 https://pypi.org/simple/ >/dev/null || fail "Pas d'accès à internet. Il est requis pour l'installation seulement."

# ---------------------------------------------------------------- 2. Python
step "2/7  Python (installé pour Transcr8 seulement, sans toucher au reste du Mac)"
if [[ ! -x "$UV" ]]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh || fail "Impossible d'installer uv."
fi
"$UV" python install 3.11 || fail "Impossible d'installer Python 3.11."
ok "Python 3.11 prêt"

# ---------------------------------------------------------------- 3. Programme
step "3/7  Copie du programme"
mkdir -p "$APPCODE"
rsync -a --delete \
  --exclude ".git" --exclude ".venv" --exclude "build" --exclude "dist" --exclude "models" \
  --exclude "__pycache__" --exclude "*.zip" --exclude "*.command" --exclude "node_modules" \
  "$SRC/" "$APPCODE/"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$APPCODE/transcr8/__init__.py")
ok "Transcr8 $VERSION copié dans : $APPCODE"

# ---------------------------------------------------------------- 4. Bibliothèques
step "4/7  Bibliothèques (audio, Whisper, reconnaissance des voix…) — quelques minutes"
[[ -x "$VENV/bin/python" ]] || "$UV" venv --python 3.11 "$VENV"
VIRTUAL_ENV="$VENV" "$UV" pip install -r "$APPCODE/requirements.txt" || fail "Installation des bibliothèques impossible."
ok "Bibliothèques installées"

# ---------------------------------------------------------------- 5. Modèles
step "5/7  Modèles de transcription et de voix (~5 Go, une seule fois)"
if [[ -d "$APPCODE/models/whisper-large-v3" && -d "$APPCODE/models/whisper-large-v3-turbo" \
      && -d "$APPCODE/models/spkrec-ecapa-voxceleb" ]]; then
  ok "Modèles déjà présents"
else
  # un téléchargement interrompu reprend là où il s'était arrêté
  (cd "$APPCODE" && "$VENV/bin/python" packaging/download_models.py) || fail "Téléchargement des modèles impossible."
  ok "Modèles installés"
fi
if ! ls "$APPCODE"/models/qwen2.5-*-instruct-4bit/*.safetensors >/dev/null 2>&1; then   # dossier sans poids = téléchargement interrompu
  # résumé et traduction : facultatif, l'installation continue même si ce téléchargement échoue
  if (cd "$APPCODE" && "$VENV/bin/python" packaging/download_models.py --llm); then
    ok "Modèle de résumé et de traduction installé"
  else
    echo "  (Le résumé et la traduction ne seront pas disponibles. Relancez l'installateur plus tard.)"
  fi
fi

# ---------------------------------------------------------------- 6. Application
step "6/7  Création de l'application Transcr8"
DEST="/Applications"
[[ -w "$DEST" ]] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
APP="$DEST/Transcr8.app"
pkill -f "python -m transcr8" 2>/dev/null || true
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$APPCODE/transcr8/assets/captiv8.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$APPCODE/transcr8/assets/captiv8.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns" || echo "  (icône non générée)"

cat > "$APP/Contents/MacOS/Transcr8" <<EOF
#!/bin/bash
# Lanceur Transcr8 (Captiv8) — tout fonctionne hors ligne.
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
cd "$APPCODE"
exec "$VENV/bin/python" -m transcr8 >> "$SUPPORT/transcr8.log" 2>&1
EOF
chmod +x "$APP/Contents/MacOS/Transcr8"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key><string>Transcr8</string>
    <key>CFBundleIdentifier</key><string>live.captiv8.transcr8</string>
    <key>CFBundleName</key><string>Transcr8</string>
    <key>CFBundleDisplayName</key><string>Transcr8</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundleVersion</key><string>$VERSION</string>
    <key>LSMinimumSystemVersion</key><string>13.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSHumanReadableCopyright</key><string>© Captiv8</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>Transcr8 enregistre et transcrit le son de votre carte audio, entièrement sur cet ordinateur.</string>
    <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
</dict>
</plist>
EOF
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
xattr -cr "$APP" 2>/dev/null || true
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true
touch "$APP"
cp "$APPCODE/docs/Fiche_conferencier_Transcr8.pdf" "$HOME/Desktop/" 2>/dev/null || true
cp "$APPCODE/companion/Transcr8-Companion.tgz" "$HOME/Desktop/" 2>/dev/null || true
ok "Application créée : $APP"

# ---------------------------------------------------------------- 7. Vérification
step "7/7  Vérification"
(cd "$APPCODE" && HF_HUB_OFFLINE=1 "$VENV/bin/python" - <<'EOF') || fail "La vérification a échoué."
import numpy as np
import sounddevice as sd
from transcr8.asr.whisper_backend import make_backend
from transcr8.asr.vad import SileroVAD
from transcr8.speakers.embedder import EcapaEmbedder
ins = [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
print("  Cartes de son détectées :", ", ".join(ins) or "aucune")
SileroVAD(); print("  Détection de voix : OK")
EcapaEmbedder().embed(np.random.randn(48000).astype("float32") * 0.05); print("  Empreintes vocales : OK")
r = make_backend("whisper-large-v3-turbo").transcribe(np.zeros(16000 * 2, "float32"), "fr", "")
print("  Transcription (hors ligne) : OK")
EOF
ok "Tout fonctionne"

trap - ERR
echo
echo "${G}${B}Installation terminée !${N}"
echo "  • Transcr8 est dans : $DEST"
echo "  • La fiche pour les conférenciers et le module Stream Deck (Transcr8-Companion.tgz) sont sur le Bureau."
echo "  • Au premier enregistrement, macOS demandera l'accès au micro : cliquez sur « Autoriser »."
echo "  • Pour mettre à jour : relancez ce fichier. Pour désinstaller : « Désinstaller Transcr8.command »."
echo
open "$APP"
if [[ "${TRANSCR8_AUTO:-}" == "1" ]]; then   # mise à jour lancée depuis Transcr8
  echo "Mise à jour terminée. Cette fenêtre peut être fermée."
  exit 0
fi
read -r -p "Appuyez sur Entrée pour fermer cette fenêtre…" _ || true
