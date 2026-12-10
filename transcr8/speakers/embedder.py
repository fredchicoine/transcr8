"""Empreintes vocales (embeddings).

Production : ECAPA-TDNN (SpeechBrain, entraîné sur VoxCeleb), modèle local.
Repli : statistiques MFCC (uniquement pour les tests, moins précis).
"""
from __future__ import annotations

import numpy as np

from transcr8.config import models_dir

SR = 16000
ECAPA_DIR = "spkrec-ecapa-voxceleb"


def _norm(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return (v / n).astype(np.float32) if n > 0 else v.astype(np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(_norm(a), _norm(b)))


class EcapaEmbedder:
    name = "ecapa"

    def __init__(self):
        import torch
        try:
            from speechbrain.inference.speaker import EncoderClassifier
        except ImportError:
            from speechbrain.pretrained import EncoderClassifier
        src = models_dir() / ECAPA_DIR
        if not src.exists():
            raise FileNotFoundError(src)
        self.torch = torch
        self.model = EncoderClassifier.from_hparams(source=str(src), savedir=str(src),
                                                    run_opts={"device": "cpu"})

    def embed(self, audio: np.ndarray) -> np.ndarray:
        with self.torch.no_grad():
            t = self.torch.from_numpy(audio.astype(np.float32)).unsqueeze(0)
            e = self.model.encode_batch(t).squeeze().cpu().numpy()
        return _norm(e)


class MfccEmbedder:
    """Repli simple (tests). Ne pas utiliser en production."""
    name = "mfcc"

    def __init__(self, n_mfcc: int = 20):
        from scipy.fft import dct
        self.dct = dct
        self.n = n_mfcc
        n_fft, n_mels = 512, 40
        f = np.linspace(0, SR / 2, n_fft // 2 + 1)
        mel = lambda hz: 2595 * np.log10(1 + hz / 700)  # noqa: E731
        pts = 700 * (10 ** (np.linspace(mel(60), mel(7600), n_mels + 2) / 2595) - 1)
        fb = np.zeros((n_mels, len(f)))
        for i in range(n_mels):
            lo, c, hi = pts[i], pts[i + 1], pts[i + 2]
            fb[i] = np.clip(np.minimum((f - lo) / (c - lo), (hi - f) / (hi - c)), 0, None)
        self.fb, self.n_fft = fb, n_fft

    def embed(self, audio: np.ndarray) -> np.ndarray:
        hop, win = 160, 400
        if len(audio) < win:
            audio = np.pad(audio, (0, win - len(audio)))
        frames = np.lib.stride_tricks.sliding_window_view(audio, win)[::hop] * np.hanning(win)
        spec = np.abs(np.fft.rfft(frames, self.n_fft)) ** 2
        mfcc = self.dct(np.log(spec @ self.fb.T + 1e-10), axis=1, norm="ortho")[:, 1:self.n + 1]
        mfcc = mfcc - mfcc.mean(axis=0)  # CMN partielle
        return _norm(np.concatenate([np.abs(mfcc).mean(0), mfcc.std(0)]))


_cached = None


def get_embedder():
    global _cached
    if _cached is None:
        try:
            _cached = EcapaEmbedder()
        except Exception:
            _cached = MfccEmbedder()
    return _cached


def embed_windows(audio: np.ndarray, embedder=None, win_s: float = 3.0, hop_s: float = 1.5) -> list[np.ndarray]:
    emb = embedder or get_embedder()
    win, hop = int(win_s * SR), int(hop_s * SR)
    if len(audio) <= win:
        return [emb.embed(audio)]
    return [emb.embed(audio[i:i + win]) for i in range(0, len(audio) - win + 1, hop)]
