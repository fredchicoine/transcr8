"""Moteur audio : entrée, écoute, vu-mètres, enregistrement double (brut + traité).

Le callback audio ne fait que copier les blocs dans une file ; tout le
traitement se fait dans un fil séparé pour ne jamais perdre d'échantillons.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from transcr8.audio import dsp
from transcr8.audio.encoder import AudioWriter

BLOCK = 1024


@dataclass
class Meter:
    raw_peak: float = -120.0
    raw_rms: float = -120.0
    out_peak: float = -120.0
    out_rms: float = -120.0
    clip: bool = False
    clip_time: float = 0.0
    signal_lost: bool = False
    dropped_blocks: int = 0


class AudioEngine:
    def __init__(self, settings):
        self.s = settings
        self.meter = Meter()
        self._q: queue.Queue = queue.Queue(maxsize=2000)
        self._mon_q: queue.Queue = queue.Queue(maxsize=64)
        self._in_stream = None
        self._out_stream = None
        self._worker: threading.Thread | None = None
        self._running = False
        self.recording = False
        self.raw_writer: AudioWriter | None = None
        self.out_writer: AudioWriter | None = None
        self.asr_sink: Callable[[np.ndarray], None] | None = None
        self.sr = settings.samplerate
        self._last_signal = time.monotonic()
        self.on_signal_lost: Callable[[bool], None] | None = None
        self.tap: Callable[[np.ndarray], None] | None = None   # enregistrement d'intervenant
        self._last_cb = time.monotonic()      # dernier bloc reçu de la carte (chien de garde)
        self.disconnected = False
        self.reconnects = 0

    # ---------- flux ----------
    def start(self) -> None:
        """Ouvre l'entrée (vu-mètres et écoute actifs, sans enregistrer)."""
        import sounddevice as sd
        from transcr8.audio.devices import find

        self.stop()
        dev = find(self.s.input_device, True)
        if dev is None:
            raise RuntimeError("Aucune carte de son d'entrée trouvée.")
        self.channel = min(self.s.input_channel, dev.inputs - 1)
        self.sr = self.s.samplerate
        self.rec_chain = dsp.RecordChain(self.sr, self.s.chain_highpass, self.s.chain_leveler,
                                         self.s.chain_compressor, self.s.chain_limiter)
        self.asr_chain = dsp.AsrChain(self.sr)
        self._running = True
        self._open_input(dev)
        self._worker = threading.Thread(target=self._process_loop, daemon=True, name="audio-dsp")
        self._worker.start()
        self.set_monitor(self.s.monitor_enabled)

    def stop(self) -> None:
        if self.recording:
            self.stop_recording()
        self._running = False
        for st in (self._in_stream, self._out_stream):
            if st is not None:
                try:
                    st.stop()
                    st.close()
                except Exception:
                    pass
        self._in_stream = self._out_stream = None
        if self._worker:
            self._worker.join(timeout=2)
            self._worker = None

    def set_monitor(self, enabled: bool) -> None:
        import sounddevice as sd
        from transcr8.audio.devices import find

        if self._out_stream is not None:
            self._out_stream.stop()
            self._out_stream.close()
            self._out_stream = None
        self.s.monitor_enabled = enabled
        if not enabled or not self._running:
            return
        dev = find(self.s.monitor_device, False)
        if dev is None:
            return
        self._out_stream = sd.OutputStream(device=dev.index, channels=min(2, dev.outputs),
                                           samplerate=self.sr, blocksize=BLOCK, dtype="float32",
                                           callback=self._out_cb)
        self._out_stream.start()

    def _open_input(self, dev) -> None:
        import sounddevice as sd
        self._in_stream = sd.InputStream(device=dev.index, channels=self.channel + 1,
                                         samplerate=self.sr, blocksize=BLOCK, dtype="float32",
                                         callback=self._in_cb)
        self._in_stream.start()
        self._last_cb = time.monotonic()

    def check_input(self, timeout: float = 3.0) -> str:
        """Chien de garde, appelé toutes les 2 s : détecte une carte débranchée et la rouvre dès son retour.
        Retourne "ok", "lost" (déconnectée, on réessaie) ou "back" (reconnectée à l'instant)."""
        if not self._running:
            return "ok"
        st = self._in_stream
        alive = st is not None and getattr(st, "active", False) and time.monotonic() - self._last_cb < timeout
        if alive:
            return "ok"
        if not self.disconnected:
            self.disconnected = True
            self._lost_at = self._last_cb
            if self.recording and self.on_signal_lost:
                self.meter.signal_lost = True
                self.on_signal_lost(True)
        if self._try_reopen():
            self.disconnected = False
            self.reconnects += 1
            if self.recording:            # silence pour la durée de la coupure : l'audio reste calé sur la vidéo
                gap = min(time.monotonic() - self._lost_at, 600.0)
                n = int(gap * self.sr)
                for i in range(0, n, BLOCK * 8):
                    try:
                        self._q.put_nowait(np.zeros(min(BLOCK * 8, n - i), "float32"))
                    except queue.Full:
                        break
            return "back"
        return "lost"

    def _try_reopen(self) -> bool:
        import sounddevice as sd
        from transcr8.audio.devices import find
        try:
            if self._in_stream is not None:
                try:
                    self._in_stream.abort()
                    self._in_stream.close()
                except Exception:
                    pass
                self._in_stream = None
            mon = self._out_stream is not None
            if mon:
                try:
                    self._out_stream.abort()
                    self._out_stream.close()
                except Exception:
                    pass
                self._out_stream = None
            sd._terminate()           # PortAudio relit la liste des cartes (carte rebranchée)
            sd._initialize()
            dev = find(self.s.input_device, True)
            if dev is None or (self.s.input_device and dev.name != self.s.input_device):
                return False          # on attend la même carte, pas une autre
            self._open_input(dev)
            if mon or self.s.monitor_enabled:
                self.set_monitor(self.s.monitor_enabled)
            return True
        except Exception:
            return False

    def _in_cb(self, indata, frames, t, status):
        self._last_cb = time.monotonic()
        try:
            self._q.put_nowait(indata[:, self.channel].copy())
        except queue.Full:
            self.meter.dropped_blocks += 1

    def _out_cb(self, outdata, frames, t, status):
        try:
            blk = self._mon_q.get_nowait()
        except queue.Empty:
            outdata.fill(0)
            return
        n = min(frames, len(blk))
        outdata[:n] = (blk[:n] * self.s.monitor_volume)[:, None]
        outdata[n:] = 0

    # ---------- traitement ----------
    def _process_loop(self) -> None:
        while self._running:
            try:
                x = self._q.get(timeout=0.2)
            except queue.Empty:
                continue
            gain = dsp.db_to_lin(self.s.input_gain_db)
            if gain != 1.0:
                x = x * gain
            y = self.rec_chain.process(x)
            m = self.meter
            m.raw_peak, m.raw_rms = dsp.peak_dbfs(x), dsp.rms_dbfs(x)
            m.out_peak, m.out_rms = dsp.peak_dbfs(y), dsp.rms_dbfs(y)
            now = time.monotonic()
            if m.raw_peak >= -0.1:
                m.clip, m.clip_time = True, now
            elif m.clip and now - m.clip_time > 2.0:
                m.clip = False
            self._check_signal(m.raw_rms, now)
            tap = self.tap
            if tap is not None:
                tap(x.copy())
            if self._out_stream is not None:
                try:
                    self._mon_q.put_nowait(y if self.s.monitor_processed else x)
                except queue.Full:
                    pass
            if self.recording:
                self.raw_writer.write(x)
                if self.out_writer is not None:
                    self.out_writer.write(y)
                if self.asr_sink is not None:
                    self.asr_sink(self.asr_chain.process(x))

    def _check_signal(self, rms_db: float, now: float) -> None:
        if rms_db > self.s.signal_loss_dbfs:
            self._last_signal = now
            if self.meter.signal_lost:
                self.meter.signal_lost = False
                if self.on_signal_lost:
                    self.on_signal_lost(False)
        elif self.recording and not self.meter.signal_lost and \
                now - self._last_signal > self.s.signal_loss_seconds:
            self.meter.signal_lost = True
            if self.on_signal_lost:
                self.on_signal_lost(True)

    # ---------- enregistrement ----------
    def start_recording(self, session_dir: Path) -> None:
        session_dir.mkdir(parents=True, exist_ok=True)
        # Filet de sécurité : copie WAV brute, toujours, peu importe le format choisi.
        self.raw_writer = AudioWriter(session_dir / "audio_brut", self.sr, 1, "WAV 24 bits")
        self.out_writer = AudioWriter(session_dir / "audio", self.sr, 2 if self.s.stereo else 1,
                                      self.s.record_format)
        self._last_signal = time.monotonic()
        self.recording = True

    def stop_recording(self) -> None:
        self.recording = False
        time.sleep(0.1)
        for w in (self.raw_writer, self.out_writer):
            if w is not None:
                w.close()

    @property
    def elapsed(self) -> float:
        return self.raw_writer.duration if self.raw_writer else 0.0
