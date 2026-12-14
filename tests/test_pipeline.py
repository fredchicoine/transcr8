"""Chaîne complète avec un faux moteur Whisper : découpage, identification,
filtre anti-hallucinations, corrections apprises, passe finale."""
import numpy as np
import soundfile as sf

from transcr8.asr.vad import EnergyVAD
from transcr8.asr.whisper_backend import RawSegment, RawWord, Result, WhisperBackend
from transcr8.audio import dsp
from transcr8.brain.store import Brain
from transcr8.config import Settings
from transcr8.pipeline import LiveTranscriber, final_pass
from transcr8.session import Session
from transcr8.speakers.identifier import SpeakerIdentifier


class FakeBackend(WhisperBackend):
    def __init__(self):
        super().__init__("fake")
        self.calls = 0

    def transcribe(self, audio, language, prompt):
        self.calls += 1
        d = len(audio) / 16000
        if self.calls % 3 == 0:   # simule une hallucination typique
            return Result("fr", [RawSegment(0, d, "Sous-titres réalisés par la communauté d'Amara.org", -0.2, 0.1, 1.0)])
        t = "Euh, on prescrit du zarelto."
        return Result("fr", [RawSegment(0, d, t, -0.3, 0.05, 1.2, [RawWord(w, 0, d, 0.9) for w in t.split()])])


def _audio(sr=48000):
    rng = np.random.default_rng(0)
    parts = []
    for f in (180, 220, 260):
        parts.append(np.zeros(sr, np.float32))
        t = np.arange(int(sr * 2.5)) / sr
        parts.append((0.3 * np.sin(2 * np.pi * f * t) + 0.02 * rng.normal(size=t.size)).astype(np.float32))
    parts.append(np.zeros(sr, np.float32))
    return np.concatenate(parts)


def test_live_and_final(tmp_path, monkeypatch):
    monkeypatch.setenv("TRANSCR8_HOME", str(tmp_path / "home"))
    monkeypatch.setattr("transcr8.pipeline.make_vad", lambda: EnergyVAD())
    a = _audio()
    sf.write(str(tmp_path / "audio_brut.wav"), a, 48000, subtype="PCM_24")
    sess = Session(tmp_path, "Test")
    brain = Brain(tmp_path / "brain")
    brain.learn("zarelto", "Xarelto")
    ident = SpeakerIdentifier(sess)
    got = []
    live = LiveTranscriber(sess, ident, FakeBackend(), brain, Settings(), got.append)
    live.start()
    ch = dsp.AsrChain(48000)
    for i in range(0, len(a), 1024):
        live.feed(ch.process(a[i:i + 1024]))
    live.stop()
    assert len(got) == 2                         # 3 énoncés, 1 hallucination rejetée
    assert all("Xarelto" in g.text for g in got)
    assert got[0].display("epure") == "On prescrit du Xarelto."
    assert abs(got[0].start - 1.0) < 0.5
    new = final_pass(sess, tmp_path / "audio_brut.wav", ident, FakeBackend(), brain, "auto")
    assert len(new) == 2 and all(s.final for s in new)


def test_unknown_speaker_names_itself(tmp_path):
    from types import SimpleNamespace

    from transcr8.session import Segment, Speaker
    sess = Session(tmp_path, "Test")
    sess.add_speaker(Speaker("a", "Dre Bélanger", voice_id="v"))
    sess.add_speaker(Speaker("q1", "Question de la salle 1", is_unknown=True))
    sess.add_segment(Segment(0, 5, "Merci pour vos questions.", "a"))
    msgs = []
    fake = SimpleNamespace(session=sess, on_status=msgs.append)
    seg = Segment(6, 9, "Bonjour, Marie Côté, infirmière au CHUM. Ma question porte sur la dose.", "q1")
    LiveTranscriber._maybe_self_named(fake, "q1", [seg])
    sp = sess.speakers["q1"]
    assert (sp.name, sp.role, sp.organization, sp.is_unknown) == ("Marie Côté", "infirmière", "CHUM", False)
    assert msgs and "Marie Côté" in msgs[0]
    # une personne déjà connue n'est jamais renommée
    LiveTranscriber._maybe_self_named(fake, "a", [Segment(10, 12, "Je m'appelle Paul Roy.", "a")])
    assert sess.speakers["a"].name == "Dre Bélanger"
