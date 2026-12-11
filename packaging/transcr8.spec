# PyInstaller — application Mac autonome (modèles inclus, aucun réseau requis)
# Lancer depuis la racine du projet : pyinstaller packaging/transcr8.spec --noconfirm
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from transcr8 import __version__

datas, binaries, hidden = [], [], []
for pkg in ("mlx", "mlx_whisper", "speechbrain", "silero_vad", "torchaudio", "av", "lameenc",
            "sounddevice", "_sounddevice_data", "soundfile", "_soundfile_data", "reportlab", "docx",
            "pyloudnorm", "hyperpyyaml"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception as e:
        print("collect_all ignoré :", pkg, e)

datas += [(str(ROOT / "models"), "models"),
          (str(ROOT / "transcr8" / "assets"), "transcr8/assets"),
          (str(ROOT / "docs" / "Fiche_conferencier_Transcr8.pdf"), "docs")]

a = Analysis([str(ROOT / "transcr8" / "__main__.py")], pathex=[str(ROOT)], binaries=binaries,
             datas=datas, hiddenimports=hidden, excludes=["tkinter", "matplotlib", "IPython"],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Transcr8", console=False,
          target_arch="arm64", codesign_identity=None,
          entitlements_file=str(ROOT / "packaging" / "entitlements.plist"))
coll = COLLECT(exe, a.binaries, a.datas, name="Transcr8")
icon = ROOT / "packaging" / "Transcr8.icns"
app = BUNDLE(coll, name="Transcr8.app", icon=str(icon) if icon.exists() else None,
             bundle_identifier="live.captiv8.transcr8",
             info_plist={
                 "CFBundleName": "Transcr8",
                 "CFBundleDisplayName": "Transcr8",
                 "NSHumanReadableCopyright": "© Captiv8",
                 "CFBundleShortVersionString": __version__,
                 "CFBundleVersion": __version__,
                 "LSMinimumSystemVersion": "13.0",
                 "NSHighResolutionCapable": True,
                 "NSMicrophoneUsageDescription":
                     "Transcr8 enregistre et transcrit le son de votre carte audio, entièrement sur cet ordinateur.",
                 "LSApplicationCategoryType": "public.app-category.productivity",
             })
