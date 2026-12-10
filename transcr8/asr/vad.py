"""Détection de voix (VAD) et découpage en énoncés.

Silero VAD (modèle inclus dans le paquet, aucun téléchargement) ; repli sur un
VAD d'énergie si indisponible.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SR = 16000
FRAME = 512  # 32 ms à 16 kHz (taille imposée par Silero)


class EnergyVAD:
    def __init__(self, threshold_db: float = -42.0):
        self.thr = threshold_db

    def prob(self, frame: np.ndarray) -> float:
        rms = np.sqrt(np.mean(frame.astype(np.float64) ** 2)) + 1e-10
        db = 20 * np.log10(rms)
        return float(np.clip((db - self.thr) / 10 + 0.5, 0, 1))

    def reset(self) -> None:
        pass


class SileroVAD:
    def __init__(self):
        import torch
        from silero_vad import load_silero_vad
        torch.set_num_threads(1)
        self.torch = torch
        self.model = load_silero_vad()

    def prob(self, frame: np.ndarray) -> float:
        with self.torch.no_grad():
            return float(self.model(self.torch.from_numpy(frame.astype(np.float32)), SR).item())

    def reset(self) -> None:
        self.model.reset_states()


def make_vad():
    try:
        return SileroVAD()
    except Exception:
        return EnergyVAD()


@dataclass
class Utterance:
    audio: np.ndarray
    start: float          # secondes depuis le début de l'enregistrement
    speech_ratio: float

    @property
    def end(self) -> float:
        return self.start + len(self.audio) / SR


class Segmenter:
    """Machine à états : accumule la parole, coupe sur un silence ou une durée max."""

    def __init__(self, vad=None, on_speech: float = 0.5, off_speech: float = 0.35,
                 min_silence: float = 0.7, max_len: float = 20.0, min_len: float = 0.4,
                 preroll: float = 0.3):
        self.vad = vad or make_vad()
        self.on, self.off = on_speech, off_speech
        self.min_sil = int(min_silence * SR / FRAME)
        self.max_frames = int(max_len * SR / FRAME)
        self.min_frames = int(min_len * SR / FRAME)
        self.pre = int(preroll * SR / FRAME)
        self._buf = np.zeros(0, dtype=np.float32)
        self._frames: list[np.ndarray] = []
        self._probs: list[float] = []
        self._history: list[np.ndarray] = []
        self._in_speech = False
        self._silence = 0
        self._pos = 0              # trames traitées
        self._start_frame = 0

    def feed(self, audio: np.ndarray) -> list[Utterance]:
        out: list[Utterance] = []
        self._buf = np.concatenate([self._buf, audio.astype(np.float32)])
        while len(self._buf) >= FRAME:
            fr, self._buf = self._buf[:FRAME], self._buf[FRAME:]
            p = self.vad.prob(fr)
            u = self._step(fr, p)
            if u is not None:
                out.append(u)
            self._pos += 1
        return out

    def _step(self, fr: np.ndarray, p: float) -> Utterance | None:
        if not self._in_speech:
            self._history.append(fr)
            if len(self._history) > self.pre:
                self._history.pop(0)
            if p >= self.on:
                self._in_speech = True
                self._frames = list(self._history)
                self._probs = [self.on] * len(self._frames)
                self._start_frame = self._pos - len(self._history) + 1
                self._silence = 0
                self._history = []
            return None
        self._frames.append(fr)
        self._probs.append(p)
        self._silence = self._silence + 1 if p < self.off else 0
        if self._silence >= self.min_sil or len(self._frames) >= self.max_frames:
            return self._emit()
        return None

    def _emit(self) -> Utterance | None:
        frames, probs = self._frames, self._probs
        # retirer le silence final (garder ~200 ms)
        trim = max(0, self._silence - 6)
        if trim:
            frames, probs = frames[:-trim], probs[:-trim]
        self._in_speech = False
        self._frames, self._probs, self._silence = [], [], 0
        if len(frames) < self.min_frames:
            return None
        ratio = float(np.mean(np.array(probs) >= self.off))
        return Utterance(np.concatenate(frames), self._start_frame * FRAME / SR, ratio)

    def flush(self) -> list[Utterance]:
        if self._in_speech and self._frames:
            u = self._emit()
            return [u] if u else []
        return []


def split_file(audio16k: np.ndarray, vad=None, max_len: float = 28.0) -> list[Utterance]:
    """Découpage d'un fichier complet pour la passe finale."""
    seg = Segmenter(vad, min_silence=0.5, max_len=max_len)
    utts: list[Utterance] = []
    step = SR * 10
    for i in range(0, len(audio16k), step):
        utts.extend(seg.feed(audio16k[i:i + step]))
    utts.extend(seg.flush())
    return utts
