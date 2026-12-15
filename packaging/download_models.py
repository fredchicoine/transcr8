"""Télécharge les modèles UNE FOIS (sur la machine de compilation) dans models/.
Ensuite, l'application fonctionne entièrement hors ligne."""
import os
import platform
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "0"
from huggingface_hub import snapshot_download  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "models"
MAC = sys.platform == "darwin" and platform.machine() == "arm64"

MODELS = {
    "spkrec-ecapa-voxceleb": "speechbrain/spkrec-ecapa-voxceleb",
}
if MAC:
    MODELS["whisper-large-v3-turbo"] = "mlx-community/whisper-large-v3-turbo"
    MODELS["whisper-large-v3"] = "mlx-community/whisper-large-v3-mlx"
else:
    MODELS["faster-whisper-large-v3-turbo"] = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
    MODELS["faster-whisper-large-v3"] = "Systran/faster-whisper-large-v3"

# Modèle de langue (résumé, traduction) : 7B si 16 Go de mémoire ou plus, sinon 1.5B.
#   --llm      seulement le modèle de langue (mise à jour d'une installation existante)
#   --no-llm   sans le modèle de langue
LLM_ONLY, NO_LLM = "--llm" in sys.argv, "--no-llm" in sys.argv
if MAC and not NO_LLM:
    try:
        import subprocess
        mem = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])) / 2**30
    except Exception:
        mem = 16
    if mem >= 15:
        MODELS["qwen2.5-7b-instruct-4bit"] = "mlx-community/Qwen2.5-7B-Instruct-4bit"
    else:
        MODELS["qwen2.5-1.5b-instruct-4bit"] = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
if LLM_ONLY:
    MODELS = {k: v for k, v in MODELS.items() if k.startswith("qwen")}

for local, repo in MODELS.items():
    dst = ROOT / local
    print(f"→ {repo}  ⇒  {dst}")
    for attempt in range(3):   # un téléchargement interrompu reprend où il s'était arrêté
        snapshot_download(repo, local_dir=dst)
        if not repo.startswith("mlx-community/Qwen") or any(dst.glob("*.safetensors")):
            break
        print("  Fichiers du modèle incomplets, nouvelle tentative…")
    else:
        sys.exit(f"Le modèle {repo} n'a pas pu être téléchargé au complet. Relancez plus tard.")

if LLM_ONLY:
    print("Modèle de langue prêt dans", ROOT)
    sys.exit(0)
# Vérifie que l'empreinte vocale se charge hors ligne
os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(ROOT.parent))
from transcr8.speakers.embedder import EcapaEmbedder  # noqa: E402
import numpy as np  # noqa: E402
e = EcapaEmbedder().embed(np.random.randn(16000 * 3).astype("float32") * 0.1)
print("Empreinte vocale OK, dimension", e.shape)
print("Modèles prêts dans", ROOT)
