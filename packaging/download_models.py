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

for local, repo in MODELS.items():
    dst = ROOT / local
    print(f"→ {repo}  ⇒  {dst}")
    snapshot_download(repo, local_dir=dst)

# Vérifie que l'empreinte vocale se charge hors ligne
os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(ROOT.parent))
from transcr8.speakers.embedder import EcapaEmbedder  # noqa: E402
import numpy as np  # noqa: E402
e = EcapaEmbedder().embed(np.random.randn(16000 * 3).astype("float32") * 0.1)
print("Empreinte vocale OK, dimension", e.shape)
print("Modèles prêts dans", ROOT)
