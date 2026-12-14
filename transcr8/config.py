"""Chemins et réglages globaux. Tout reste sur le disque local."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from transcr8 import APP_NAME

# Aucun accès réseau : les modèles sont fournis avec l'application.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")


def app_support_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = Path(os.environ.get("TRANSCR8_HOME", base / APP_NAME))
    d.mkdir(parents=True, exist_ok=True)
    return d


def resources_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def asset(name: str) -> Path:
    """Éléments de marque (logo Captiv8) livrés avec le paquet."""
    return Path(__file__).resolve().parent / "assets" / name


def models_dir() -> Path:
    env = os.environ.get("TRANSCR8_MODELS")
    return Path(env) if env else resources_dir() / "models"


@dataclass
class Settings:
    # Audio
    input_device: str = ""
    input_channel: int = 0            # canal de la carte où arrive la sortie matrice
    samplerate: int = 48000
    output_dir: str = str(Path.home() / "Documents" / APP_NAME)
    record_format: str = "WAV 24 bits"  # voir audio.encoder.FORMATS
    stereo: bool = False
    input_gain_db: float = 0.0
    chain_highpass: bool = True
    chain_leveler: bool = True
    chain_compressor: bool = True
    chain_limiter: bool = True
    monitor_device: str = ""
    monitor_enabled: bool = False
    monitor_volume: float = 0.8
    monitor_processed: bool = True
    signal_loss_seconds: float = 8.0
    signal_loss_dbfs: float = -60.0
    # Transcription
    language: str = "auto"            # auto (fr/en), fr, en
    live_model: str = "whisper-large-v3-turbo"
    final_model: str = "whisper-large-v3"
    final_pass: bool = True
    view_mode: str = "epure"          # verbatim | epure
    active_lexicons: list[str] = field(default_factory=list)
    unknown_label: str = "Question de la salle"
    number_unknowns: bool = True
    speaker_threshold: float = 0.45   # cosinus minimum pour reconnaître une voix enregistrée
    client_styles: dict = field(default_factory=dict)   # client → style maison à l'export
    auto_name_intro: bool = True      # une voix inconnue qui se nomme au micro est renommée automatiquement
    cluster_threshold: float = 0.55   # cosinus minimum pour regrouper des voix inconnues
    # Export
    export_logo: str = ""
    export_style: str = "bandeau"       # epure | bandeau | couverture
    export_brand: str = "captiv8"     # captiv8 | client | both
    export_client_color: bool = True
    client_logos: dict = field(default_factory=dict)   # nom du client → logo (mémorisé)
    export_timestamps: bool = True
    timecode_offset: float = 0.0
    loudness_target: float = -16.0
    # Télécommande (Stream Deck / Companion)
    remote_enabled: bool = True
    remote_port: int = 8765
    remote_lan: bool = False          # False : seulement ce Mac (127.0.0.1)
    remote_token: str = ""
    # Sortie sous-titres (2e écran)
    captions_out: dict = field(default_factory=lambda: {
        "screen": "", "mode": "", "bg": "#000000", "fg": "#ffffff", "name_color": "#ffcc00", "size": 60,
        "lines": 2, "names": True, "position": "bottom", "align": "left", "font": "Helvetica Neue",
        "upper": False, "outline": False, "margin": 6, "dim_old": False})

    @classmethod
    def path(cls) -> Path:
        return app_support_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        p = cls.path()
        s = cls()
        if p.exists():
            try:
                data = json.loads(p.read_text("utf-8"))
                for k, v in data.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
            except Exception:
                pass
        return s

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), "utf-8")
