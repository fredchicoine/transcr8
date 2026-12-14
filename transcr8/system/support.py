"""Journal d'activité et rapport pour le soutien technique."""
from __future__ import annotations

import json
import logging
import logging.handlers
import platform
import sys
import time
import zipfile
from pathlib import Path

from transcr8.config import app_support_dir


def logs_dir() -> Path:
    d = app_support_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def setup_logging() -> None:
    """Journal tournant (5 × 2 Mo) dans ~/Library/Application Support/Transcr8/logs, plus les plantages."""
    root = logging.getLogger()
    if any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        return
    h = logging.handlers.RotatingFileHandler(logs_dir() / "transcr8.log", maxBytes=2_000_000, backupCount=5,
                                             encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    root.addHandler(h)
    root.setLevel(logging.INFO)

    def hook(tp, val, tb):
        logging.getLogger("transcr8").critical("Erreur non gérée", exc_info=(tp, val, tb))
        sys.__excepthook__(tp, val, tb)
    sys.excepthook = hook


def thermal_state() -> int:
    """0 normal, 1 tiède, 2 chaud (le Mac ralentit), 3 critique. -1 si inconnu (hors Mac)."""
    if sys.platform != "darwin":
        return -1
    try:
        from Foundation import NSProcessInfo
        return int(NSProcessInfo.processInfo().thermalState())
    except Exception:
        return -1


def _system_info() -> dict:
    from transcr8 import __version__
    info = {"transcr8": __version__, "python": sys.version, "platform": platform.platform(),
            "machine": platform.machine(), "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "thermal_state": thermal_state()}
    try:
        import sounddevice as sd
        info["audio_devices"] = [{"name": d["name"], "in": d["max_input_channels"], "out": d["max_output_channels"],
                                  "sr": d["default_samplerate"]} for d in sd.query_devices()]
    except Exception as e:
        info["audio_devices"] = f"indisponible ({e})"
    for mod in ("numpy", "PySide6", "mlx_whisper", "faster_whisper", "torch", "speechbrain", "mlx_lm"):
        try:
            m = __import__(mod)
            info.setdefault("modules", {})[mod] = getattr(m, "__version__", "?")
        except Exception:
            info.setdefault("modules", {})[mod] = "absent"
    return info


def make_report(dest_dir: Path, extra: dict | None = None) -> Path:
    """Zip : journaux, réglages (sans jeton), infos système. Aucun audio ni texte de client."""
    from transcr8.config import Settings
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / time.strftime("Transcr8_rapport_soutien_%Y-%m-%d_%Hh%M.zip")
    settings = json.loads(json.dumps(Settings.load().__dict__, default=str))
    for k in list(settings):
        if "token" in k or "secret" in k:
            settings[k] = "***" if settings[k] else ""
    settings.pop("client_logos", None)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(logs_dir().glob("transcr8.log*")):
            z.write(f, f"logs/{f.name}")
        inst = app_support_dir() / "installation.log"
        if inst.exists():
            z.write(inst, "installation.log")
        z.writestr("reglages.json", json.dumps(settings, ensure_ascii=False, indent=1))
        z.writestr("systeme.json", json.dumps({**_system_info(), **(extra or {})}, ensure_ascii=False, indent=1))
    return out
