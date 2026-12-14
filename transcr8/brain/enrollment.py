"""Enregistrement vocal standardisé des intervenants.

Texte lu (environ 40 s, bilingue) :
 1. Identité : « Je m'appelle [Prénom Nom], j'épelle : [N-O-M]. Je suis [fonction] chez [organisation]. »
 2. Consentement : « J'accepte que ma voix soit utilisée pour m'identifier dans les transcriptions. »
 3. Phrase de référence française (identique pour tous).
 4. « My name is [Name]. » + phrase de référence anglaise.
Nom de fichier standard : NOM_Prenom.m4a (vérification croisée).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from transcr8.audio import dsp

CONSENT_FR = "J'accepte que ma voix soit utilisée pour m'identifier dans les transcriptions."
CONSENT_EN = "I agree that my voice may be used to identify me in transcriptions."
REF_FR = ("Ce matin, Julie a pris le train de huit heures pour rejoindre ses collègues à Québec. "
          "Malgré la pluie et le vent du nord, elle souriait en pensant au gâteau aux fraises "
          "qui l'attendait chez sa grand-mère.")
REF_EN = ("This morning, the bright sunlight poured through the window while we discussed the "
          "results of the study. Few things are as quiet as a large room just before the meeting begins.")

SCRIPT_FR = f"""1. « Je m'appelle [Prénom Nom], j'épelle : [N-O-M]. Je suis [fonction] chez [organisation]. »
2. « {CONSENT_FR} »
3. « {REF_FR} »
4. « My name is [Prénom Nom]. {REF_EN} »"""

MIN_SECONDS = 20.0
MAX_CLIP_RATIO = 0.001
MIN_SNR_DB = 15.0
SAME_SPEAKER_MIN = 0.35   # cosinus minimal entre fenêtres (une seule voix)


@dataclass
class Quality:
    duration: float
    clip_ratio: float
    snr_db: float
    speech_ratio: float
    single_speaker: float          # cohérence entre fenêtres (cosinus minimal)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass
class EnrollmentResult:
    name: str = ""
    spelled: str = ""
    role: str = ""
    organization: str = ""
    consent: bool = False
    consent_text: str = ""
    languages: list[str] = field(default_factory=list)
    transcript: str = ""
    filename_hint: str = ""
    name_mismatch: bool = False
    quality: Quality | None = None
    embedding: np.ndarray | None = None


def load_audio_16k(path: Path) -> np.ndarray:
    """Lit WAV/MP3/M4A/AIFF… et retourne du mono 16 kHz."""
    path = Path(path)
    try:
        import soundfile as sf
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception:
        data, sr = _decode_with_av(path)
    mono = data.mean(axis=1) if data.ndim == 2 else data
    return dsp.resample_to_16k(mono, sr)


def _decode_with_av(path: Path):
    """M4A (Dictaphone iPhone) et autres formats compressés, via PyAV (inclus)."""
    import av
    chunks, sr = [], 16000
    with av.open(str(path)) as c:
        st = c.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono", rate=16000)
        for frame in c.decode(st):
            for f in res.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in res.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    return np.concatenate(chunks).reshape(-1, 1), sr


def check_quality(audio: np.ndarray, embed_windows_fn=None, vad=None) -> Quality:
    from transcr8.asr.vad import FRAME, make_vad
    from transcr8.speakers.embedder import cosine, embed_windows

    dur = len(audio) / 16000
    clip = float(np.mean(np.abs(audio) >= 0.999)) if audio.size else 0.0
    v = vad or make_vad()
    frames = [audio[i:i + FRAME] for i in range(0, len(audio) - FRAME + 1, FRAME)]
    probs = np.array([v.prob(f) for f in frames]) if frames else np.zeros(1)
    energies = np.array([np.sqrt(np.mean(f.astype(np.float64) ** 2)) + 1e-10 for f in frames]) if frames else np.ones(1)
    speech = energies[probs >= 0.5]
    noise = energies[probs < 0.3]
    speech_ratio = float(np.mean(probs >= 0.5))
    if speech.size and noise.size:
        snr = float(20 * np.log10(np.median(speech) / np.percentile(noise, 50)))
    else:
        snr = 40.0 if speech.size else 0.0
    speech_audio = np.concatenate([f for f, p in zip(frames, probs) if p >= 0.5]) if speech.size else audio
    embs = (embed_windows_fn or embed_windows)(speech_audio)
    centroid = np.mean(embs, axis=0)
    single = min(cosine(e, centroid) for e in embs) if embs else 0.0

    q = Quality(dur, clip, snr, speech_ratio, single)
    if dur < MIN_SECONDS:
        q.problems.append(f"Trop court ({dur:.0f} s) : il faut au moins {MIN_SECONDS:.0f} secondes.")
    if clip > MAX_CLIP_RATIO:
        q.problems.append("Son saturé : baisser le niveau d'enregistrement.")
    if snr < MIN_SNR_DB:
        q.problems.append(f"Trop de bruit de fond (rapport signal/bruit {snr:.0f} dB).")
    if speech_ratio < 0.3:
        q.problems.append("Pas assez de voix détectée dans le fichier.")
    if len(embs) >= 3 and single < SAME_SPEAKER_MIN:
        q.problems.append("Plus d'une voix semble présente : une seule personne doit parler.")
    return q


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def name_from_filename(path: Path) -> str:
    """NOM_Prenom.m4a → « Prenom NOM » (vide si le fichier ne suit pas la norme)."""
    stem = Path(path).stem
    parts = [p for p in re.split(r"[_\s]+", stem) if p]
    if len(parts) < 2:
        return ""
    last, first = parts[0], " ".join(parts[1:])
    return f"{first.replace('-', ' ').title().replace(' ', '-') if '-' in first else first.title()} {last.upper()}"


def parse_transcript(text: str) -> dict:
    """Extrait nom, épellation, fonction, organisation et consentement."""
    t = " ".join(text.split())
    out = {"name": "", "spelled": "", "role": "", "organization": "", "consent": False, "consent_text": ""}
    m = re.search(r"je m['’]appelle\s+(.+?)(?:[,.]|\s+j['’]épelle|\s+je suis)", t, re.I)
    if not m:
        m = re.search(r"my name is\s+(.+?)[,.]", t, re.I)
    if m:
        out["name"] = m.group(1).strip(" ,.")
    m = re.search(r"j['’]épelle\s*:?\s*(.+?)\.\s", t + " ", re.I)
    if m:
        letters = re.findall(r"\b([A-Za-zÀ-ÿ])\b", m.group(1))
        out["spelled"] = "".join(letters).upper()
    m = re.search(r"je suis\s+(.+?)\s+(?:chez|à|au|aux|pour|de la|du)\s+(.+?)\.", t, re.I)
    if m:
        out["role"], out["organization"] = m.group(1).strip(" ,"), m.group(2).strip(" ,")
    else:
        m = re.search(r"je suis\s+(.+?)\.", t, re.I)
        if m:
            out["role"] = m.group(1).strip(" ,")
    if not out["role"]:   # présentation en anglais : « I am/I'm [title] at [organization]. »
        m = re.search(r"\bI(?: am|['’]m)\s+(?:an?\s+|the\s+)?(.+?)\s+(?:at|with|for|of)\s+(.+?)\.", t, re.I)
        if m:
            out["role"], out["organization"] = m.group(1).strip(" ,"), m.group(2).strip(" ,")
    if not out["spelled"]:
        m = re.search(r"(?:spelled|spelt|that['’]s spelled)\s*:?\s*(.+?)\.\s", t + " ", re.I)
        if m:
            out["spelled"] = "".join(re.findall(r"\b([A-Za-z])\b", m.group(1))).upper()
    m = re.search(r"(j['’]accepte que ma voix[^.]*\.|i agree that my voice[^.]*\.)", t, re.I)
    if m:
        out["consent"], out["consent_text"] = True, m.group(1)
    return out


def apply_spelling(name: str, spelled: str) -> str:
    """Corrige l'orthographe du nom de famille à partir de l'épellation.
    Si le nom transcrit correspond déjà (accents mis à part), il est gardé tel quel."""
    from difflib import SequenceMatcher
    if not spelled or not name:
        return name
    parts = name.split()
    target = _strip_accents(spelled).upper()
    norm = [_strip_accents(p).upper().replace("-", "") for p in parts]
    if target in norm:
        return name
    i = max(range(len(parts)), key=lambda k: SequenceMatcher(None, norm[k], target).ratio())
    parts[i] = spelled.capitalize()
    return " ".join(parts)


def enroll_file(path: Path, backend=None) -> EnrollmentResult:
    """Analyse complète d'un fichier d'enregistrement. Ne sauvegarde rien :
    l'interface affiche la fiche à valider, puis appelle Brain.add_voice."""
    from transcr8.asr.vad import make_vad
    from transcr8.speakers.embedder import embed_windows

    audio = load_audio_16k(path)
    res = EnrollmentResult(filename_hint=name_from_filename(path))
    vad = make_vad()
    res.quality = check_quality(audio, vad=vad)
    embs = embed_windows(audio)
    c = np.mean(embs, axis=0)
    res.embedding = (c / np.linalg.norm(c)).astype(np.float32)
    if backend is not None:
        r = backend.transcribe_fr_en(audio, "auto", [])
        text = " ".join(s.text.strip() for s in r.segments)
        # second passage dans l'autre langue pour la portion anglaise
        res.transcript = text
        res.languages = sorted({r.language} | ({"en"} if re.search(r"my name is", text, re.I) else set()))
        info = parse_transcript(text)
        res.name = apply_spelling(info["name"], info["spelled"])
        res.spelled, res.role, res.organization = info["spelled"], info["role"], info["organization"]
        res.consent, res.consent_text = info["consent"], info["consent_text"]
    if not res.name:
        res.name = res.filename_hint
    if res.filename_hint and res.name:
        a = _strip_accents(res.filename_hint).lower().split()
        b = _strip_accents(res.name).lower().split()
        res.name_mismatch = not (set(a) & set(b))
    return res
