"""Protection contre les hallucinations de Whisper.

Couches :
1. VAD en amont : rien n'est envoyé au modèle pendant un silence ou de la musique.
2. Rejet par métriques : no_speech_prob élevé + faible confiance, ratio de
   compression élevé (boucles).
3. Liste noire des phrases fantômes connues (« Sous-titres réalisés par… »).
4. Coupure des boucles de répétition.
5. Les passages à faible confiance sont SURLIGNÉS, jamais inventés.
6. Comparaison direct / passe finale : les écarts importants sont signalés.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

PHANTOMS = [
    r"sous[- ]titr(?:es|age).*",
    r"merci d'avoir regard[ée].*",
    r"abonnez[- ]vous.*",
    r"n'oubliez pas de (?:vous abonner|liker).*",
    r"amara\.org",
    r"thank you for watching.*",
    r"thanks for watching.*",
    r"please subscribe.*",
    r"subtitles? by.*",
    r"transcri(?:bed|ption) by.*",
    r"www\.[\w.]+",
    r"♪+",
    r"\[(?:musique|music|applaudissements|applause|rires|silence)\]",
    r"\.{3,}",
]
_PHANTOM_RE = re.compile(r"^\s*(?:" + "|".join(PHANTOMS) + r")\s*$", re.IGNORECASE)
_PHANTOM_INLINE = re.compile(r"(?:sous[- ]titres réalisés par[^.]*\.?|amara\.org)", re.IGNORECASE)

NO_SPEECH_MAX = 0.6
LOGPROB_REJECT = -1.0
COMPRESSION_MAX = 2.4
LOGPROB_FLAG = -0.7        # en dessous : passage à vérifier
WORD_PROB_FLAG = 0.45      # mot incertain


def logprob_to_conf(avg_logprob: float) -> float:
    import math
    return max(0.0, min(1.0, math.exp(avg_logprob)))


def collapse_loops(text: str, max_repeat: int = 2) -> str:
    """« merci merci merci merci » → « merci merci » ; idem pour les phrases."""
    words = text.split()
    norm = lambda ws: [w.lower().strip(".,!?…") for w in ws]  # noqa: E731
    for n in range(8, 0, -1):
        i, out = 0, []
        limit = max_repeat if n == 1 else 1
        while i < len(words):
            chunk = norm(words[i:i + n])
            reps = 1
            if len(chunk) == n:
                while norm(words[i + reps * n:i + (reps + 1) * n]) == chunk:
                    reps += 1
            if reps > limit:
                out.extend(words[i:i + n * limit])
                i += reps * n
            else:
                out.append(words[i])
                i += 1
        words = out
    return " ".join(words)


def is_phantom(text: str) -> bool:
    t = text.strip()
    return not t or bool(_PHANTOM_RE.match(t))


def filter_segment(text: str, avg_logprob: float, no_speech_prob: float,
                   compression_ratio: float, speech_ratio: float = 1.0) -> tuple[str | None, bool]:
    """Retourne (texte nettoyé ou None si rejeté, signalé_incertain)."""
    if no_speech_prob > NO_SPEECH_MAX and avg_logprob < LOGPROB_REJECT:
        return None, False
    if speech_ratio < 0.15:              # le VAD n'entend presque pas de voix
        return None, False
    if is_phantom(text):
        return None, False
    t = _PHANTOM_INLINE.sub("", text).strip()
    if compression_ratio > COMPRESSION_MAX:
        t = collapse_loops(t)
    if not t:
        return None, False
    flagged = avg_logprob < LOGPROB_FLAG or compression_ratio > COMPRESSION_MAX
    return t, flagged


def divergence(a: str, b: str) -> float:
    """0 = identique, 1 = complètement différent."""
    return 1.0 - SequenceMatcher(None, a.lower().split(), b.lower().split()).ratio()
