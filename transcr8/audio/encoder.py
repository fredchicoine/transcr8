"""Écriture des fichiers audio, sûre en cas de plantage.

- WAV : en-tête mis à jour à chaque flush (récupérable après une panne).
- MP3 : flux continu (lisible même si l'enregistrement est interrompu).
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
import soundfile as sf

FORMATS = {
    "WAV 16 bits": ("wav", "PCM_16", None),
    "WAV 24 bits": ("wav", "PCM_24", None),
    "MP3 128 kbps": ("mp3", None, 128),
    "MP3 192 kbps": ("mp3", None, 192),
    "MP3 256 kbps": ("mp3", None, 256),
    "MP3 320 kbps": ("mp3", None, 320),
}

FLUSH_EVERY_S = 2.0


class AudioWriter:
    def __init__(self, path: Path, samplerate: int, channels: int, fmt: str):
        kind, subtype, bitrate = FORMATS[fmt]
        self.kind = kind
        self.sr = samplerate
        self.channels = channels
        self.path = Path(path).with_suffix("." + kind)
        self._lock = threading.Lock()
        self._since_flush = 0
        self.frames = 0
        if kind == "wav":
            self._sf = sf.SoundFile(str(self.path), "w", samplerate, channels, subtype=subtype, format="WAV")
        else:
            import lameenc
            enc = lameenc.Encoder()
            enc.set_bit_rate(bitrate)
            enc.set_in_sample_rate(samplerate)
            enc.set_channels(channels)
            enc.set_quality(2)  # 2 = haute qualité
            self._enc = enc
            self._fh = open(self.path, "wb")

    def write(self, mono: np.ndarray) -> None:
        data = mono.reshape(-1, 1)
        if self.channels == 2:
            data = np.repeat(data, 2, axis=1)
        with self._lock:
            if self.kind == "wav":
                self._sf.write(data)
            else:
                pcm = (np.clip(data, -1, 1) * 32767).astype(np.int16)
                self._fh.write(self._enc.encode(pcm.tobytes()))
            self.frames += len(mono)
            self._since_flush += len(mono)
            if self._since_flush >= FLUSH_EVERY_S * self.sr:
                self.flush()

    def flush(self) -> None:
        self._since_flush = 0
        if self.kind == "wav":
            self._sf.flush()
        else:
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            if self.kind == "wav":
                self._sf.close()
            else:
                self._fh.write(self._enc.flush())
                self._fh.close()

    @property
    def duration(self) -> float:
        return self.frames / self.sr


def bytes_per_second(fmt: str, samplerate: int, channels: int) -> float:
    kind, subtype, bitrate = FORMATS[fmt]
    if kind == "mp3":
        return bitrate * 1000 / 8
    bits = 16 if subtype == "PCM_16" else 24
    return samplerate * channels * bits / 8


def normalize_loudness(src: Path, dst: Path, target_lufs: float = -16.0) -> float | None:
    """Normalisation de loudness à l'export (si pyloudnorm est disponible)."""
    try:
        import pyloudnorm as pyln
    except ImportError:
        return None
    data, sr = sf.read(str(src), dtype="float32")
    meter = pyln.Meter(sr)
    loud = meter.integrated_loudness(data)
    out = pyln.normalize.loudness(data, loud, target_lufs)
    peak = np.max(np.abs(out))
    if peak > 0.89:  # ~ -1 dBFS
        out = out * (0.89 / peak)
    sf.write(str(dst), out, sr, subtype="PCM_24")
    return float(loud)
