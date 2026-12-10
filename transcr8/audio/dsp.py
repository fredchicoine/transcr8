"""Traitements audio temps réel (par blocs, avec état).

Deux circuits :
- chaîne « transcription » : passe-haut + normalisation légère (la reconnaissance
  vocale préfère un son peu traité) ;
- chaîne « enregistrement » : passe-haut, leveler (AGC lent), compresseur doux,
  limiteur.
Les calculs de gain se font par sous-blocs vectorisés pour rester légers.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import signal


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def lin_to_db(x: float | np.ndarray) -> float | np.ndarray:
    return 20.0 * np.log10(np.maximum(x, 1e-10))


def peak_dbfs(x: np.ndarray) -> float:
    return float(lin_to_db(np.max(np.abs(x)) if x.size else 0.0))


def rms_dbfs(x: np.ndarray) -> float:
    return float(lin_to_db(np.sqrt(np.mean(x.astype(np.float64) ** 2)) if x.size else 0.0))


def _coef(time_s: float, rate: float) -> float:
    """Coefficient de lissage d'un filtre à un pôle pour une constante de temps."""
    if time_s <= 0:
        return 0.0
    return math.exp(-1.0 / (time_s * rate))


class HighPass:
    def __init__(self, samplerate: int, cutoff: float = 80.0, order: int = 2):
        self.sos = signal.butter(order, cutoff, btype="highpass", fs=samplerate, output="sos")
        self.zi = signal.sosfilt_zi(self.sos) * 0.0

    def process(self, x: np.ndarray) -> np.ndarray:
        y, self.zi = signal.sosfilt(self.sos, x, zi=self.zi)
        return y.astype(np.float32)


class _SubBlockGain:
    """Base : calcule un gain par sous-bloc puis l'interpole sur les échantillons."""

    sub = 64

    def __init__(self, samplerate: int):
        self.sr = samplerate
        self.sub_rate = samplerate / self.sub
        self.gain_db = 0.0

    def _apply(self, x: np.ndarray, target_gains_db: np.ndarray, attack: float, release: float) -> np.ndarray:
        a_att = _coef(attack, self.sub_rate)
        a_rel = _coef(release, self.sub_rate)
        g = self.gain_db
        out = np.empty_like(target_gains_db)
        for i, t in enumerate(target_gains_db):
            a = a_att if t < g else a_rel   # baisser vite, remonter lentement
            g = a * g + (1.0 - a) * t
            out[i] = g
        prev = self.gain_db
        self.gain_db = g
        # interpolation linéaire du gain entre sous-blocs
        n = x.shape[0]
        pts = np.concatenate(([prev], out))
        xp = np.arange(len(pts)) * self.sub
        gains = np.interp(np.arange(n), xp, pts)
        return (x * (10.0 ** (gains / 20.0))).astype(np.float32)

    def _frames(self, x: np.ndarray) -> np.ndarray:
        n = x.shape[0]
        k = max(1, int(math.ceil(n / self.sub)))
        pad = np.zeros(k * self.sub, dtype=np.float32)
        pad[:n] = x
        return pad.reshape(k, self.sub)


class Leveler(_SubBlockGain):
    """AGC lent : égalise les orateurs forts et faibles (périodes de questions)."""

    def __init__(self, samplerate: int, target_db: float = -20.0, max_boost_db: float = 12.0,
                 max_cut_db: float = 12.0, gate_db: float = -50.0):
        super().__init__(samplerate)
        self.target = target_db
        self.max_boost = max_boost_db
        self.max_cut = max_cut_db
        self.gate = gate_db
        self.level_db = target_db
        self.a_level = _coef(0.4, self.sub_rate)

    def process(self, x: np.ndarray) -> np.ndarray:
        fr = self._frames(x)
        rms = lin_to_db(np.sqrt(np.mean(fr.astype(np.float64) ** 2, axis=1)))
        targets = np.empty(len(rms))
        for i, r in enumerate(rms):
            if r > self.gate:  # ne pas remonter le bruit de fond pendant les silences
                self.level_db = self.a_level * self.level_db + (1 - self.a_level) * r
            targets[i] = np.clip(self.target - self.level_db, -self.max_cut, self.max_boost)
        return self._apply(x, targets, attack=1.0, release=3.0)


class Compressor(_SubBlockGain):
    def __init__(self, samplerate: int, threshold_db: float = -18.0, ratio: float = 3.0,
                 attack: float = 0.010, release: float = 0.150, makeup_db: float = 3.0):
        super().__init__(samplerate)
        self.thr, self.ratio = threshold_db, ratio
        self.attack, self.release, self.makeup = attack, release, makeup_db

    def process(self, x: np.ndarray) -> np.ndarray:
        fr = self._frames(x)
        peak = lin_to_db(np.max(np.abs(fr), axis=1))
        over = np.maximum(peak - self.thr, 0.0)
        targets = -over * (1.0 - 1.0 / self.ratio) + self.makeup
        return self._apply(x, targets, self.attack, self.release)


class Limiter(_SubBlockGain):
    sub = 32

    def __init__(self, samplerate: int, ceiling_db: float = -1.0, release: float = 0.08):
        super().__init__(samplerate)
        self.ceiling = ceiling_db
        self.release = release

    def process(self, x: np.ndarray) -> np.ndarray:
        fr = self._frames(x)
        peak = lin_to_db(np.max(np.abs(fr), axis=1))
        targets = np.minimum(self.ceiling - peak, 0.0)
        y = self._apply(x, targets, attack=0.0, release=self.release)
        c = db_to_lin(self.ceiling)
        return np.clip(y, -c, c)  # filet de sécurité absolu


class RecordChain:
    """Chaîne pour le fichier enregistré et l'écoute."""

    def __init__(self, samplerate: int, highpass=True, leveler=True, compressor=True, limiter=True):
        self.hp = HighPass(samplerate) if highpass else None
        self.lev = Leveler(samplerate) if leveler else None
        self.comp = Compressor(samplerate) if compressor else None
        self.lim = Limiter(samplerate) if limiter else None

    def process(self, x: np.ndarray) -> np.ndarray:
        for stage in (self.hp, self.lev, self.comp, self.lim):
            if stage is not None:
                x = stage.process(x)
        return x


class AsrChain:
    """Chaîne pour la transcription : passe-haut, normalisation douce, 16 kHz."""

    TARGET_SR = 16000

    def __init__(self, samplerate: int):
        self.sr = samplerate
        self.hp = HighPass(samplerate)
        g = math.gcd(self.TARGET_SR, samplerate)
        self.up, self.down = self.TARGET_SR // g, samplerate // g

    def process(self, x: np.ndarray) -> np.ndarray:
        y = self.hp.process(x)
        if self.up != self.down:
            y = signal.resample_poly(y, self.up, self.down).astype(np.float32)
        return y


def resample_to_16k(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return x.astype(np.float32)
    g = math.gcd(16000, sr)
    return signal.resample_poly(x, 16000 // g, sr // g).astype(np.float32)


def normalize_peak(x: np.ndarray, target_db: float = -3.0) -> np.ndarray:
    p = np.max(np.abs(x)) if x.size else 0.0
    if p < 1e-6:
        return x
    return (x * (db_to_lin(target_db) / p)).astype(np.float32)
