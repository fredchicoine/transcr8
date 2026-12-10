"""Moteurs Whisper locaux.

- Mac Apple Silicon : mlx-whisper (accéléré par la puce, aucun réseau).
- Autres plateformes : faster-whisper (repli, utile aussi pour les tests).
Les modèles sont lus depuis le dossier models/ fourni avec l'application.
"""
from __future__ import annotations

import platform
import sys
import threading
from dataclasses import dataclass, field

import numpy as np

from transcr8.asr.cleanup import VERBATIM_PROMPT
from transcr8.config import models_dir

ALLOWED_LANGS = ("fr", "en")
BILINGUAL_PROMPT = "Euh, hum… OK. Um, uh, so."


@dataclass
class RawWord:
    text: str
    start: float
    end: float
    prob: float


@dataclass
class RawSegment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float
    words: list[RawWord] = field(default_factory=list)


@dataclass
class Result:
    language: str
    segments: list[RawSegment]


def build_prompt(language: str, terms: list[str], max_chars: int = 600) -> str:
    """Invite initiale : hésitations (pour garder le verbatim) + lexique actif."""
    base = VERBATIM_PROMPT.get(language, BILINGUAL_PROMPT)
    if not terms:
        return base
    glossary = ", ".join(dict.fromkeys(t.strip() for t in terms if t.strip()))
    room = max_chars - len(base) - 2
    if len(glossary) > room:
        glossary = glossary[:room].rsplit(",", 1)[0]
    return f"{glossary}. {base}"


class WhisperBackend:
    _lock = threading.Lock()  # un seul décodage à la fois par processus

    def __init__(self, model_name: str):
        self.model_name = model_name

    def transcribe(self, audio: np.ndarray, language: str | None, prompt: str) -> Result:
        raise NotImplementedError

    def transcribe_fr_en(self, audio: np.ndarray, mode: str, terms: list[str],
                         hint: str | None = None) -> Result:
        """mode: auto | fr | en. En auto, la langue est détectée puis limitée à fr/en."""
        if mode in ALLOWED_LANGS:
            return self.transcribe(audio, mode, build_prompt(mode, terms))
        short = len(audio) < 16000 * 2.0
        if short and hint in ALLOWED_LANGS:   # énoncé court : garder la langue précédente
            return self.transcribe(audio, hint, build_prompt(hint, terms))
        res = self.transcribe(audio, None, build_prompt("", terms))
        if res.language not in ALLOWED_LANGS:
            lang = hint if hint in ALLOWED_LANGS else "fr"
            res = self.transcribe(audio, lang, build_prompt(lang, terms))
        return res


class MlxBackend(WhisperBackend):
    def __init__(self, model_name: str):
        super().__init__(model_name)
        import mlx_whisper  # noqa: F401
        self.path = str(models_dir() / model_name)

    def transcribe(self, audio, language, prompt):
        import mlx_whisper
        kw = dict(path_or_hf_repo=self.path, language=language,
                  initial_prompt=prompt, word_timestamps=True, condition_on_previous_text=False,
                  temperature=(0.0, 0.2, 0.4), compression_ratio_threshold=2.4,
                  logprob_threshold=-1.0, no_speech_threshold=0.6, verbose=None,
                  hallucination_silence_threshold=1.0)
        with self._lock:
            try:
                r = mlx_whisper.transcribe(audio.astype(np.float32), **kw)
            except TypeError:  # version sans hallucination_silence_threshold
                kw.pop("hallucination_silence_threshold")
                r = mlx_whisper.transcribe(audio.astype(np.float32), **kw)
        segs = [RawSegment(s["start"], s["end"], s["text"], s.get("avg_logprob", 0.0),
                           s.get("no_speech_prob", 0.0), s.get("compression_ratio", 1.0),
                           [RawWord(w["word"], w["start"], w["end"], w.get("probability", 1.0))
                            for w in s.get("words", [])])
                for s in r.get("segments", [])]
        return Result(r.get("language", language or ""), segs)


class FasterBackend(WhisperBackend):
    _models: dict = {}

    def __init__(self, model_name: str):
        super().__init__(model_name)
        from faster_whisper import WhisperModel
        path = models_dir() / ("faster-" + model_name)
        key = str(path)
        if key not in self._models:
            self._models[key] = WhisperModel(key if path.exists() else model_name.replace("whisper-", ""),
                                             device="auto", compute_type="int8")
        self.model = self._models[key]

    def transcribe(self, audio, language, prompt):
        with self._lock:
            gen, info = self.model.transcribe(
                audio.astype(np.float32), language=language, initial_prompt=prompt,
                word_timestamps=True, condition_on_previous_text=False, vad_filter=False,
                temperature=[0.0, 0.2, 0.4], compression_ratio_threshold=2.4,
                log_prob_threshold=-1.0, no_speech_threshold=0.6,
            )
            segs = [RawSegment(s.start, s.end, s.text, s.avg_logprob, s.no_speech_prob,
                               s.compression_ratio,
                               [RawWord(w.word, w.start, w.end, w.probability) for w in (s.words or [])])
                    for s in gen]
        return Result(info.language, segs)


def make_backend(model_name: str) -> WhisperBackend:
    if sys.platform == "darwin" and platform.machine() == "arm64":
        try:
            return MlxBackend(model_name)
        except ImportError:
            pass
    return FasterBackend(model_name)
