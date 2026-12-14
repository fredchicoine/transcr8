import json

import numpy as np
import pytest

from transcr8.asr import hallucination as hal
from transcr8.asr.cleanup import clean_text, french_typography
from transcr8.asr.vad import EnergyVAD, Segmenter
from transcr8.audio import dsp
from transcr8.audio.encoder import AudioWriter
from transcr8.brain.enrollment import apply_spelling, name_from_filename, parse_transcript
from transcr8.brain.store import Brain, VoiceRecord
from transcr8.export.writers import EXPORTERS, ExportOptions, build, export
from transcr8.session import STATE_RECORDING, Segment, Session, Speaker
from transcr8.speakers.identifier import SpeakerIdentifier, Voice


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TRANSCR8_HOME", str(tmp_path / "home"))


# ---------- nettoyage ----------
@pytest.mark.parametrize("src,exp", [
    ("Euh, je pense que, euh, c'est le le bon choix.", "Je pense que c'est le bon choix."),
    ("Thank you, um, my question is, uh, about dosage.", "Thank you, my question is about dosage."),
    ("Bon, euh je crois que oui.", "Bon, je crois que oui."),
    ("On va, on va faire le point.", "On va faire le point."),
    ("Um, so we, uh, we need to start.", "So we need to start."),
    ("C'est très très important, non non.", "C'est très très important, non non."),
    ("hum. Bonjour.", "Bonjour."),
])
def test_clean(src, exp):
    assert clean_text(src) == exp


def test_clean_keeps_meaning_words():
    # « heureux » contient « heu » : ne doit pas être touché
    assert clean_text("Je suis heureux d'être ici.") == "Je suis heureux d'être ici."
    assert clean_text("Umberto a un parapluie.") == "Umberto a un parapluie."


def test_typo():
    assert french_typography("Vraiment?") == "Vraiment ?"
    assert french_typography("Il est 10:30") == "Il est 10:30"


# ---------- hallucinations ----------
def test_phantoms_rejected():
    assert hal.filter_segment("Sous-titres réalisés par la communauté d'Amara.org", -0.3, 0.1, 1.2)[0] is None
    assert hal.filter_segment("Merci d'avoir regardé!", -0.3, 0.1, 1.2)[0] is None
    assert hal.filter_segment("Bonjour à tous", -1.5, 0.9, 1.2)[0] is None
    assert hal.filter_segment("Bonjour à tous", -0.2, 0.1, 1.2, speech_ratio=0.05)[0] is None
    t, f = hal.filter_segment("Bonjour à tous", -0.2, 0.1, 1.2)
    assert t == "Bonjour à tous" and not f
    assert hal.filter_segment("Bonjour", -0.9, 0.1, 1.2)[1] is True


def test_loops():
    assert hal.collapse_loops("merci merci merci merci merci") == "merci merci"
    assert hal.collapse_loops("on y va on y va on y va maintenant") == "on y va maintenant"


# ---------- DSP ----------
def test_chain_limits_and_levels():
    sr = 48000
    t = np.arange(sr) / sr
    loud = (0.99 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    ch = dsp.RecordChain(sr)
    out = np.concatenate([ch.process(loud[i:i + 1024]) for i in range(0, sr, 1024)])
    assert np.max(np.abs(out)) <= dsp.db_to_lin(-1.0) + 1e-6
    quiet = (0.01 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    lev = dsp.Leveler(sr)
    for _ in range(8):
        y = np.concatenate([lev.process(quiet[i:i + 1024]) for i in range(0, sr, 1024)])
    assert dsp.rms_dbfs(y) > dsp.rms_dbfs(quiet) + 6


def test_asr_chain_resamples():
    x = np.zeros(4800, dtype=np.float32)
    assert len(dsp.AsrChain(48000).process(x)) == 1600
    assert abs(len(dsp.AsrChain(44100).process(np.zeros(4410, np.float32))) - 1600) <= 1


def test_writers(tmp_path):
    import soundfile as sf
    x = (0.3 * np.sin(np.arange(48000) / 10)).astype(np.float32)
    w = AudioWriter(tmp_path / "a", 48000, 2, "WAV 24 bits")
    w.write(x)
    w.flush()
    # lisible avant même la fermeture (récupération après plantage)
    assert sf.info(str(tmp_path / "a.wav")).frames == 48000
    w.close()
    m = AudioWriter(tmp_path / "b", 48000, 1, "MP3 192 kbps")
    m.write(x)
    m.close()
    assert (tmp_path / "b.mp3").stat().st_size > 1000


# ---------- VAD ----------
def test_segmenter_cuts_on_silence():
    sr = 16000
    tone = (0.3 * np.sin(np.arange(sr * 2) * 0.2)).astype(np.float32)
    sil = np.zeros(sr, dtype=np.float32)
    audio = np.concatenate([sil, tone, sil, tone, sil])
    seg = Segmenter(EnergyVAD())
    utts = []
    for i in range(0, len(audio), 1600):
        utts += seg.feed(audio[i:i + 1600])
    utts += seg.flush()
    assert len(utts) == 2
    assert abs(utts[0].start - 1.0) < 0.4 and abs(utts[1].start - 4.0) < 0.4


# ---------- session ----------
def test_session_roundtrip_and_recovery(tmp_path):
    s = Session(tmp_path / "s1", "Colloque", "CHUM")
    s.add_speaker(Speaker("a", "Dre Julie Bélanger", "cardiologue", "CHUM"))
    s.add_segment(Segment(0, 2, "Euh, bonjour.", "a", "fr"))
    s.add_marker(3, "Début période de questions")
    s.state = STATE_RECORDING
    s.save(force=True)
    assert Session.find_interrupted(tmp_path) == [tmp_path / "s1"]
    r = Session.load(tmp_path / "s1")
    assert r.segments[0].display("epure") == "Bonjour."
    assert r.segments[0].display("verbatim") == "Euh, bonjour."
    assert len(r.timeline()) == 2


def test_merge_speakers(tmp_path):
    s = Session(tmp_path / "s")
    s.add_speaker(Speaker("x", "A"))
    s.add_speaker(Speaker("y", "B"))
    s.add_segment(Segment(0, 1, "a", "x"))
    s.add_segment(Segment(1, 2, "b", "y"))
    s.merge_speakers("x", "y")
    assert {g.speaker for g in s.segments} == {"x"} and "y" not in s.speakers


# ---------- identification ----------
def _vec(seed):
    v = np.random.default_rng(seed).normal(size=192).astype(np.float32)
    return v / np.linalg.norm(v)


def test_identifier(tmp_path):
    s = Session(tmp_path / "s")
    julie = _vec(1)
    ident = SpeakerIdentifier(s, [Voice("v1", julie, "Julie Bélanger", "cardiologue")])
    noisy = julie + 0.3 * _vec(9)
    assert ident.identify(noisy, 3.0) == "voix_v1"
    assert s.speakers["voix_v1"].name == "Julie Bélanger"
    q1 = ident.identify(_vec(2), 3.0)
    assert s.speakers[q1].name == "Question de la salle 1"
    assert ident.identify(_vec(2) + 0.2 * _vec(7), 3.0) == q1     # même voix inconnue
    q2 = ident.identify(_vec(3), 3.0)
    assert s.speakers[q2].name == "Question de la salle 2"
    assert ident.identify(_vec(50), 0.6) == q2                     # trop court : intervenant précédent
    ident.save(tmp_path / "s")
    other = SpeakerIdentifier(s)
    other.load(tmp_path / "s")
    assert len(other.clusters) == 3


# ---------- cerveau ----------
def test_brain(tmp_path):
    b = Brain(tmp_path / "brain")
    b.learn("zarelto", "Xarelto")
    assert b.apply_corrections("On prescrit du Zarelto ce matin.") == "On prescrit du Xarelto ce matin."
    rec = b.add_voice(VoiceRecord("", "Julie Bélanger", consent=True, expires="2000-01-01"), _vec(1))
    assert "Bélanger" in b.terms_for([])
    assert b.active_voices() == []          # expirée
    assert b.purge_expired() == ["Julie Bélanger"]
    assert not list((tmp_path / "brain" / "voix").glob(f"{rec.id}.*"))
    lex = tmp_path / "lex.txt"
    lex.write_text("# médical\nXarelto\nfibrillation auriculaire\n", "utf-8")
    assert b.import_lexicon("Médical", lex) == 2
    assert Brain(tmp_path / "brain").lexicons["Médical"] == ["Xarelto", "fibrillation auriculaire"]


# ---------- enregistrement standardisé ----------
def test_parse_enrollment():
    t = ("Je m'appelle Julie Belanger, j'épelle : B, E, L, A, N, G, E, R. Je suis cardiologue chez CHUM. "
         "J'accepte que ma voix soit utilisée pour m'identifier dans les transcriptions. Ce matin...")
    info = parse_transcript(t)
    assert info["name"] == "Julie Belanger"
    assert info["spelled"] == "BELANGER"
    assert info["role"] == "cardiologue" and info["organization"] == "CHUM"
    assert info["consent"]
    assert apply_spelling("Julie Bélanger", "BELANGER") == "Julie Bélanger"
    assert apply_spelling("Julie Blanger", "BELANGER") == "Julie Belanger"
    assert name_from_filename("BELANGER_Julie.m4a") == "Julie BELANGER"


# ---------- exports ----------
def test_exports(tmp_path):
    s = Session(tmp_path / "s", "Colloque cardio", "CHUM", "Montréal")
    s.add_speaker(Speaker("a", "Dre Julie Bélanger", "cardiologue", "CHUM"))
    s.add_speaker(Speaker("salle1", "Question de la salle 1", is_unknown=True))
    s.add_segment(Segment(0, 2, "Euh, bonjour à tous.", "a", "fr"))
    s.add_segment(Segment(2.5, 5, "On commence?", "a", "fr", flagged=True))
    s.add_marker(6, "Début période de questions")
    s.add_segment(Segment(7, 9, "Um, my question is about dosage.", "salle1", "en"))
    blocks = build(s, ExportOptions())
    assert len(blocks) == 3 and "cardiologue" in blocks[0].speaker
    for kind in EXPORTERS:
        p = export(s, kind, tmp_path / "out", ExportOptions(highlight_uncertain=True))
        assert p.stat().st_size > 50
    txt = (tmp_path / "out.txt").read_text("utf-8")
    assert "Bonjour à tous. On commence" in txt and "Euh" not in txt
    assert "DÉBUT PÉRIODE DE QUESTIONS" in txt and "Captiv8" in txt
    srt = (tmp_path / "out.srt").read_text("utf-8")
    assert "00:00:07,000 --> 00:00:09,000" in srt
    assert json.loads((tmp_path / "out.json").read_text("utf-8"))["title"] == "Colloque cardio"


def test_client_logo_modes(tmp_path):
    from PIL import Image
    logo = tmp_path / "client.png"
    Image.new("RGB", (800, 300), (0, 90, 150)).save(logo)   # logo large (proportions gardées)
    s = Session(tmp_path / "s", "Assemblée", "Client X")
    s.add_speaker(Speaker("a", "Marie"))
    s.add_segment(Segment(0, 2, "Bonjour à tous.", "a", "fr"))
    for brand in ("captiv8", "client", "both"):
        for kind in ("PDF", "Word (.docx)", "Texte (.txt)"):
            p = export(s, kind, tmp_path / f"o_{brand}", ExportOptions(logo=str(logo), brand=brand))
            assert p.stat().st_size > 100
    assert "Captiv8" not in (tmp_path / "o_client.txt").read_text("utf-8")
    assert "CLIENT X" in (tmp_path / "o_client.txt").read_text("utf-8")
    assert "Captiv8" in (tmp_path / "o_both.txt").read_text("utf-8")
    # sans fichier de logo, on revient à Captiv8
    p = export(s, "Texte (.txt)", tmp_path / "o_none", ExportOptions(logo="", brand="client"))
    assert "Captiv8" in p.read_text("utf-8")


def test_accent_from_logo(tmp_path):
    from PIL import Image
    from transcr8.export.pdf_brand import CAPTIV8_RED, accent_from_logo
    blue = tmp_path / "b.png"
    im = Image.new("RGB", (200, 100), (255, 255, 255))
    im.paste((0, 92, 147), (0, 0, 120, 100))
    im.save(blue)
    c = accent_from_logo(str(blue))
    r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    assert b > r and b > 100                           # bleu détecté
    grey = tmp_path / "g.png"
    Image.new("RGB", (50, 50), (128, 128, 128)).save(grey)
    assert accent_from_logo(str(grey)) == CAPTIV8_RED   # logo sans couleur : rouge Captiv8


def test_remote_server():
    import json
    import socket
    import urllib.error
    import urllib.request

    from transcr8.remote import RemoteServer

    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    calls = []
    srv = RemoteServer(lambda n, p: calls.append((n, p)) or {"message": "ok"},
                       lambda: {"recording": False}, port=port,
                       captions=lambda n: [{"text": "Bonjour.", "speaker": "A", "new_speaker": True}][:n])
    srv.start()
    try:
        base = f"http://127.0.0.1:{port}/api"
        get = lambda u: json.loads(urllib.request.urlopen(base + u, timeout=3).read())
        assert get("/status") == {"recording": False}
        assert json.loads(urllib.request.urlopen(base[:-4] + "/api/captions?n=1", timeout=3).read())["items"][0]["text"] == "Bonjour."
        assert b"Transcr8" in urllib.request.urlopen(base[:-4] + "/captions", timeout=3).read()
        assert get("/action/note?text=Diapo%2012")["ok"]
        r = urllib.request.Request(base + "/action/questions_start", data=b"{}", method="POST")
        assert json.loads(urllib.request.urlopen(r, timeout=3).read())["ok"]
        assert calls == [("note", {"text": "Diapo 12"}), ("questions_start", {})]
        try:
            get("/action/formatage")
            assert False
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv.stop()
    try:
        RemoteServer(lambda n, p: {}, dict, port=port, lan=True).start()
        assert False, "un jeton est requis en réseau"
    except ValueError:
        pass


def test_export_english_labels(tmp_path):
    from transcr8.export import i18n
    from transcr8.export.writers import ExportOptions, export
    from transcr8.session import Segment, Session, Speaker
    s = Session(tmp_path / "s", "Board meeting", "ACME", "Montreal")
    s.add_speaker(Speaker("q", "Question de la salle 2", is_unknown=True))
    s.add_segment(Segment(0, 3, "What about the budget?", "q", "en"))
    s.add_marker(0, "Début période de questions")
    p = export(s, "Texte (.txt)", tmp_path / "out", ExportOptions(lang="en"))
    t = p.read_text()
    assert "Question from the floor 2" in t and "Q&A BEGINS" in t and "SPEAKERS" in t and "Duration" in t
    assert "Durée" not in t and i18n.LANG == "fr"


def test_client_pack(tmp_path):
    from openpyxl import load_workbook

    from transcr8.brain.client_pack import SHEET_EVENT, SHEET_LEX, SHEET_SPK, make_template, read_pack
    d = tmp_path / "ACME_Colloque"
    wbp = make_template(d / "Transcr8_Preparation.xlsx")
    wb = load_workbook(wbp)
    ev = wb[SHEET_EVENT]
    ev["B6"], ev["B7"], ev["B10"] = "ACME Santé", "Colloque 2026", "fr+en"
    sp = wb[SHEET_SPK]
    for c, v in zip("ABCDEFGH", ["Julie", "Bélanger", "Cardiologue", "CHUM", "fr", "", "oui", "oui"]):
        sp[f"{c}7"] = v
    for c, v in zip("ABCDEFGH", ["Marc", "Roy", "", "", "en", "", "non", "non"]):
        sp[f"{c}8"] = v
    wb[SHEET_LEX]["A9"] = "Xarelto"
    wb.save(wbp)
    (d / "Voix").mkdir()
    (d / "Voix" / "BELANGER_Julie.m4a").write_bytes(b"x")
    (d / "Logo").mkdir()
    (d / "Logo" / "logo_acme.png").write_bytes(b"x")
    (d / "glossaire.txt").write_text("Apixaban\n# commentaire\nXarelto\n", "utf-8")
    p = read_pack(d)
    assert p.client == "ACME Santé" and p.event["title"] == "Colloque 2026"
    assert [s.name for s in p.speakers] == ["Julie Bélanger", "Marc Roy"]
    assert p.language_code() == "auto"
    assert len(p.voices) == 1 and p.logo.name == "logo_acme.png"
    terms = p.all_terms()
    assert terms[:2] == ["Xarelto", "Apixaban"] and "Julie Bélanger" in terms and "CHUM" in terms
    assert [s.name for s in p.missing_voices()] == ["Marc Roy"]
    assert any("Marc Roy" in w for w in p.warnings)


def test_parse_transcript_english():
    from transcr8.brain.enrollment import parse_transcript
    r = parse_transcript("My name is Mark Thompson, spelled T-H-O-M-P-S-O-N. I am a hematologist at "
                         "Jewish General Hospital. I agree that my voice may be used to identify me in transcriptions.")
    assert r["name"] == "Mark Thompson" and r["spelled"] == "THOMPSON"
    assert r["role"] == "hematologist" and r["organization"] == "Jewish General Hospital" and r["consent"]
    r = parse_transcript("Je m'appelle Julie Bélanger, j'épelle : B-É-L-A-N-G-E-R. Je suis cardiologue au CHUM. "
                         "J'accepte que ma voix soit utilisée pour m'identifier dans les transcriptions.")
    assert r["name"] == "Julie Bélanger" and r["role"] == "cardiologue" and r["organization"] == "CHUM"


def test_find_intro():
    from transcr8.speakers.self_intro import find_intro
    ok = {
        "Bonjour, je m'appelle Marie Côté, je suis infirmière au CHUM. Ma question": ("Marie Côté", "CHUM", "infirmière"),
        "Oui bonjour, Marie Côté du CHUM. J'aimerais savoir": ("Marie Côté", "CHUM", ""),
        "Euh, mon nom est Jean de la Fontaine, de l'Université Laval.": ("Jean de la Fontaine", "Université Laval", ""),
        "Hi, my name is John Smith, I'm a pharmacist at Pfizer.": ("John Smith", "Pfizer", "pharmacist"),
        "Thank you. I'm Sarah O'Brien with McGill University Health Centre.": ("Sarah O'Brien", "McGill University Health Centre", ""),
        "Je m'appelle Marie et j'ai une question.": ("Marie", "", ""),
    }
    for text, exp in ok.items():
        r = find_intro(text)
        assert r and (r.name, r.organization, r.role) == exp, text
    for text in ["Je suis content de voir que les résultats sont bons.", "Je suis d'accord avec le Dr Tremblay.",
                 "Merci. Comme disait Marc Tremblay du CHUM, on doit ajuster.",
                 "Bonjour Julie Bélanger, merci pour la présentation.", "I'm wondering whether the dose matters.",
                 "Je suis la présidente du comité.", "Thank you Doctor Smith. My question is about dosage."]:
        assert find_intro(text) is None, text


def test_replace_all_and_clip(tmp_path):
    import numpy as np
    import soundfile as sf

    from transcr8.audio.playback import load_clip
    from transcr8.session import Segment, Session
    s = Session(tmp_path, "T")
    s.add_segment(Segment(0, 2, "On prescrit du zarelto, puis Zarelto encore.", "a"))
    s.add_segment(Segment(2, 4, "Le zarelto, encore.", "a"))
    assert s.count_matches("zarelto") == 3
    assert s.replace_all("zarelto", "Xarelto") == 3
    assert s.segments[0].text == "On prescrit du Xarelto, puis Xarelto encore." and s.segments[0].edited
    sf.write(str(tmp_path / "audio_brut.wav"), np.zeros(48000 * 5, "float32"), 48000)
    data, sr = load_clip(tmp_path, 1.0, 2.0)
    assert sr == 48000 and abs(len(data) / sr - 2.2) < 0.01


def test_input_watchdog(monkeypatch):
    import time as _t
    from types import SimpleNamespace

    from transcr8.audio.engine import AudioEngine
    from transcr8.config import Settings
    e = AudioEngine(Settings())
    e._running, e.recording, e.sr = True, True, 48000
    events = []
    e.on_signal_lost = events.append
    e._in_stream = SimpleNamespace(active=True)
    e._last_cb = _t.monotonic()
    assert e.check_input() == "ok"
    e._last_cb -= 10                                  # plus aucun bloc depuis 10 s : débranchée
    monkeypatch.setattr(e, "_try_reopen", lambda: False)
    assert e.check_input() == "lost" and events == [True]
    monkeypatch.setattr(e, "_try_reopen", lambda: True)
    assert e.check_input() == "back" and e.reconnects == 1
    gap = sum(len(e._q.get_nowait()) for _ in range(e._q.qsize())) / 48000
    assert 9.5 < gap < 11                             # la coupure est comblée par du silence


def test_support_report(tmp_path, monkeypatch):
    import json
    import zipfile
    monkeypatch.setenv("TRANSCR8_HOME", str(tmp_path / "home"))
    from transcr8.config import Settings
    from transcr8.system import support
    s = Settings.load()
    s.remote_token = "secret123"
    s.save()
    support.setup_logging()
    import logging
    logging.getLogger("transcr8").warning("test du journal")
    for h in logging.getLogger().handlers:
        h.flush()
    p = support.make_report(tmp_path / "out")
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        reg = json.loads(z.read("reglages.json"))
    assert "systeme.json" in names and any(n.startswith("logs/") for n in names)
    assert reg["remote_token"] == "***"


def test_caption_wrap():
    from transcr8.ui.caption_output import items_to_runs, wrap
    items = [{"text": "un deux trois quatre", "speaker": "A", "new_speaker": True},
             {"text": "cinq six", "speaker": "B", "new_speaker": True}]
    runs = items_to_runs(items, names=True)
    lines = wrap(runs, 14, lambda t, n: len(t))          # largeur en « caractères »
    txt = [" ".join(r.text for r in ln) for ln in lines]
    assert txt == ["A : un deux", "trois quatre", "B : cinq six"]
    cc = [" ".join(r.text for r in ln) for ln in wrap(items_to_runs(items, names=False, upper=True), 40,
                                                       lambda t, n: len(t))]
    assert cc == ["UN DEUX TROIS QUATRE", "CINQ SIX"]


def test_house_style():
    from transcr8.export.house_style import HouseStyle
    nb = " "
    t = 'Le docteur Tremblay arrive à 14h30. Un docteur est là. "Oui" : 12500 patients, 50% en 2026.'
    out = HouseStyle(titles="short", hours="fr", quotes="fr", thousands="space", percent="space").apply(t)
    assert out == (f"Le Dr Tremblay arrive à 14{nb}h{nb}30. Un docteur est là. «{nb}Oui{nb}» : "
                   f"12{nb}500 patients, 50{nb}% en 2026.")
    assert HouseStyle(titles="long", hours="colon").apply("Dre Côté, 9 h 05.") == "Docteure Côté, 9:05."
    assert HouseStyle().apply(t) == t


class _FakeLLM:
    """Faux modèle : traduit en préfixant « EN: », résume en reprenant le début des lignes."""
    def __init__(self, merge_lines=False):
        self.calls, self.merge_lines = [], merge_lines

    def chat(self, system, user, max_tokens=1024):
        self.calls.append(user)
        if "translator" in system:
            lines = [ln for ln in user.splitlines() if "|" in ln]
            if self.merge_lines and len(lines) > 1:
                return "1| tout fusionné"
            return "\n".join(f"{ln.split('|')[0]}| EN:{ln.split('|', 1)[1].strip()}" for ln in lines)
        if "décisions" in user:
            return "- On ajuste la posologie dès lundi."
        return "- La clairance baisse chez le patient âgé.\n- Points :"


def test_summary_and_translation(tmp_path):
    from transcr8.export.ai_docs import questions_from_floor, summarize, translate_session, write_summary
    from transcr8.export.writers import ExportOptions, export
    from transcr8.session import Segment, Session, Speaker
    s = Session(tmp_path / "s", "Colloque", "CHUM", "Montréal")
    s.add_speaker(Speaker("a", "Julie Bélanger"))
    s.add_speaker(Speaker("q", "Question de la salle 1", is_unknown=True))
    s.add_segment(Segment(0, 5, "La clairance baisse chez le patient âgé.", "a", "fr"))
    s.add_segment(Segment(6, 9, "Merci. Est-ce qu'on ajuste la dose chez le patient âgé ?", "q", "fr"))
    qs = questions_from_floor(s)
    assert qs and qs[0][2].replace("\u202f", " ") == "Est-ce qu'on ajuste la dose chez le patient âgé ?"
    summ = summarize(s, _FakeLLM())
    assert summ.key_points == ["La clairance baisse chez le patient âgé."]
    assert summ.decisions == ["On ajuste la posologie dès lundi."]
    files = write_summary(s, summ, tmp_path / "Transcription - Colloque")
    assert "QUESTIONS DE LA SALLE" in files[0].read_text() and files[-1].suffix == ".docx"
    tr = translate_session(s, _FakeLLM(), "en")
    assert [x.text[:3] for x in tr.segments] == ["EN:", "EN:"] and s.segments[0].text.startswith("La")
    t = export(tr, "Sous-titres SRT", tmp_path / "tr", ExportOptions(lang="en", mode="verbatim")).read_text()
    assert "EN:La clairance" in t
    tr2 = translate_session(s, _FakeLLM(merge_lines=True), "en")   # repli ligne par ligne
    assert all(x.text.startswith("EN:") for x in tr2.segments)


def test_updater(tmp_path, monkeypatch):
    import io
    import json
    import zipfile

    from transcr8.system import updater
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("fredchicoine-transcr8-abc1234/Installer Transcr8.command", "#!/bin/bash\n")
        z.writestr("fredchicoine-transcr8-abc1234/transcr8/__init__.py", "")
    seen = []

    def fake(req):
        seen.append(req)
        url = req.full_url
        if url.endswith("/commits/main"):
            return json.dumps({"sha": "abc1234full", "commit": {"message": "Nouveau\n\ndétail",
                                                               "committer": {"date": "2026-12-14T10:00:00Z"}}}).encode()
        if "/compare/" in url:
            return json.dumps({"commits": [{"commit": {"message": "A"}}, {"commit": {"message": "B\nx"}}]}).encode()
        return buf.getvalue()
    monkeypatch.setattr(updater, "_opener", fake)
    last = updater.latest("tok")
    assert (last.sha, last.message, last.date) == ("abc1234full", "Nouveau", "2026-12-14")
    assert updater.changes_since("tok", "old", last.sha) == ["B", "A"]
    src = updater.download("tok", last.sha, tmp_path / "dl")
    assert (src / "Installer Transcr8.command").is_file() and updater.installed_sha(src) == "abc1234full"
    assert seen[0].get_header("Authorization") == "Bearer tok"
