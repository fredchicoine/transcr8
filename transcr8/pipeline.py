"""Transcription en direct et passe finale."""
from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

from transcr8.asr import hallucination as hal
from transcr8.asr.vad import SR, Segmenter, Utterance, make_vad
from transcr8.session import Segment, Session, Word
from transcr8.speakers.embedder import get_embedder
from transcr8.speakers.identifier import SpeakerIdentifier


def utterance_to_segments(utt: Utterance, result, speaker: str, brain, offset: float = 0.0) -> list[Segment]:
    out = []
    for rs in result.segments:
        text, flagged = hal.filter_segment(rs.text, rs.avg_logprob, rs.no_speech_prob,
                                           rs.compression_ratio, utt.speech_ratio)
        if text is None:
            continue
        if brain is not None:
            text = brain.apply_corrections(text)
        words = [Word(w.text, utt.start + offset + w.start, utt.start + offset + w.end, w.prob)
                 for w in rs.words]
        if any(w.prob < hal.WORD_PROB_FLAG for w in words) and len(words) <= 4:
            flagged = True
        out.append(Segment(start=utt.start + offset + rs.start, end=utt.start + offset + rs.end,
                           text=text, speaker=speaker, language=result.language,
                           confidence=hal.logprob_to_conf(rs.avg_logprob), flagged=flagged, words=words))
    return out


class LiveTranscriber:
    """Reçoit l'audio 16 kHz du moteur, découpe, transcrit, identifie l'intervenant."""

    def __init__(self, session: Session, identifier: SpeakerIdentifier, backend, brain, settings,
                 on_segment: Callable[[Segment], None], on_status: Callable[[str], None] = lambda s: None):
        self.session, self.ident, self.backend, self.brain, self.s = session, identifier, backend, brain, settings
        self.on_segment, self.on_status = on_segment, on_status
        self.embedder = get_embedder()
        self._audio_q: queue.Queue = queue.Queue()
        self._utt_q: queue.Queue = queue.Queue()
        self._running = False
        self.last_lang: str | None = None
        self.lag = 0.0

    def start(self) -> None:
        self._running = True
        self.segmenter = Segmenter(make_vad())
        self._t1 = threading.Thread(target=self._seg_loop, daemon=True, name="vad")
        self._t2 = threading.Thread(target=self._asr_loop, daemon=True, name="asr-live")
        self._t1.start()
        self._t2.start()

    def feed(self, audio16k: np.ndarray) -> None:
        self._audio_q.put(audio16k)

    def stop(self, wait: bool = True) -> None:
        self._audio_q.put(None)
        if wait:
            self._t1.join(timeout=5)
            self._utt_q.put(None)
            self._t2.join(timeout=120)
        self._running = False

    def _seg_loop(self) -> None:
        while True:
            a = self._audio_q.get()
            if a is None:
                for u in self.segmenter.flush():
                    self._utt_q.put(u)
                return
            for u in self.segmenter.feed(a):
                self._utt_q.put(u)

    def _asr_loop(self) -> None:
        while True:
            u = self._utt_q.get()
            if u is None:
                return
            backlog = self._utt_q.qsize()
            if backlog >= 3:
                self.on_status(f"Transcription en retard ({backlog} énoncés en attente)")
            try:
                self.process(u)
            except Exception as e:  # ne jamais arrêter l'enregistrement pour une erreur de transcription
                self.on_status(f"Erreur de transcription : {e}")

    def _maybe_self_named(self, sid: str, segs: list[Segment]) -> None:
        """Une voix inconnue qui se présente (« Marie Côté, du CHUM ») est renommée aussitôt."""
        sp = self.session.speakers.get(sid)
        if sp is None or not sp.is_unknown:
            return
        prev = self.session.segments[-1].speaker if self.session.segments else None
        if prev == sid and sum(1 for x in self.session.segments if x.speaker == sid) > 2:
            return                       # pas un début de prise de parole
        from transcr8.speakers.self_intro import find_intro
        intro = find_intro(" ".join(x.text for x in segs))
        if intro is None:
            return
        old = sp.name
        self.session.rename_speaker(sid, intro.name, intro.role, intro.organization)
        extra = ", ".join(x for x in (intro.role, intro.organization) if x)
        self.on_status(f"« {old} » s'est présenté : {intro.name}" + (f" ({extra})" if extra else "")
                       + ". Cliquez sur le nom pour corriger au besoin.")

    def process(self, u: Utterance) -> list[Segment]:
        t0 = time.monotonic()
        dur = len(u.audio) / SR
        emb = self.embedder.embed(u.audio) if dur >= 0.8 else None
        sid = self.ident.identify(emb, dur)
        terms = self.brain.terms_for(self.session.lexicons) if self.brain else []
        res = self.backend.transcribe_fr_en(u.audio, self.s.language, terms, hint=self.last_lang)
        if res.language in ("fr", "en"):
            self.last_lang = res.language
        segs = utterance_to_segments(u, res, sid, self.brain)
        if segs and getattr(self.s, "auto_name_intro", True):
            self._maybe_self_named(sid, segs)
        for sg in segs:
            self.session.add_segment(sg)
            self.on_segment(sg)
        self.lag = time.monotonic() - t0
        return segs


def iter_file_16k(path: Path, block_s: float = 30.0):
    import soundfile as sf
    from transcr8.audio import dsp
    with sf.SoundFile(str(path)) as f:
        sr = f.samplerate
        for blk in f.blocks(blocksize=int(block_s * sr), dtype="float32", always_2d=True):
            yield dsp.resample_to_16k(blk.mean(axis=1), sr), f.frames / sr


def final_pass(session: Session, audio_path: Path, identifier: SpeakerIdentifier, backend, brain,
               language: str, progress: Callable[[float], None] = lambda p: None,
               cancel: Callable[[], bool] = lambda: False) -> list[Segment]:
    """Retranscrit tout l'enregistrement brut avec le modèle le plus précis."""
    embedder = get_embedder()
    seg = Segmenter(make_vad(), min_silence=0.5, max_len=28.0)
    old = list(session.segments)
    new: list[Segment] = []
    last_lang = None
    terms = brain.terms_for(session.lexicons) if brain else []
    identifier.last_sid = ""
    total, done = 1.0, 0.0

    def handle(utts):
        nonlocal last_lang
        for u in utts:
            if cancel():
                raise InterruptedError
            dur = len(u.audio) / SR
            emb = embedder.embed(u.audio) if dur >= 0.8 else None
            sid = identifier.identify(emb, dur)
            res = backend.transcribe_fr_en(u.audio, language, terms, hint=last_lang)
            if res.language in ("fr", "en"):
                last_lang = res.language
            for s in utterance_to_segments(u, res, sid, brain):
                s.final = True
                live = " ".join(o.text for o in old if o.end > s.start and o.start < s.end)
                if live and hal.divergence(live, s.text) > 0.6:
                    s.flagged = True       # écart important entre le direct et la passe finale
                new.append(s)
            progress(min(0.99, u.end / total))

    for block, total in iter_file_16k(audio_path):
        handle(seg.feed(block))
        done += len(block) / SR
    handle(seg.flush())
    progress(1.0)
    return new
