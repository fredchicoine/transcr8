"""Réécoute d'un passage pendant la correction (sur la sortie casque choisie)."""
from __future__ import annotations

from pathlib import Path

PAD = 0.6   # secondes avant/après le passage


def source_file(session_dir: Path) -> Path | None:
    """Le WAV brut de sécurité d'abord (toujours présent), sinon l'enregistrement final."""
    for name in ("audio_brut.wav", "audio.wav", "audio.mp3"):
        p = Path(session_dir) / name
        if p.exists():
            return p
    return None


def load_clip(session_dir: Path, start: float, end: float, pad: float = PAD):
    import soundfile as sf
    src = source_file(session_dir)
    if src is None:
        raise FileNotFoundError("Aucun enregistrement audio dans le dossier de la session.")
    with sf.SoundFile(str(src)) as f:
        sr = f.samplerate
        a = max(0, int((start - pad) * sr))
        b = min(f.frames, int((end + pad) * sr))
        f.seek(a)
        data = f.read(max(0, b - a), dtype="float32", always_2d=True)
    return data, sr


def play(session_dir: Path, start: float, end: float, device_name: str = "") -> float:
    """Joue le passage sans bloquer ; retourne sa durée en secondes."""
    import sounddevice as sd
    data, sr = load_clip(session_dir, start, end)
    dev = None
    if device_name:
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == device_name and d["max_output_channels"] > 0:
                dev = i
                break
    sd.stop()
    sd.play(data, sr, device=dev)
    return len(data) / sr


def stop() -> None:
    try:
        import sounddevice as sd
        sd.stop()
    except Exception:
        pass
