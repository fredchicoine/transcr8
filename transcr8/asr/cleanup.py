"""Modes verbatim et épuré.

La transcription est TOUJOURS faite en verbatim (Whisper est incité à garder
les « euh »). Le mode épuré est dérivé du verbatim :
- retire les hésitations (euh, hum, um, uh…) ;
- retire les répétitions immédiates (« le le », « je je je ») ;
- retire les faux départs répétés (« on va, on va faire » → « on va faire ») ;
- ne reformule JAMAIS : aucun mot porteur de sens n'est changé.
"""
from __future__ import annotations

import re

FILLERS = {
    "fr": ["euh", "heu", "euhm", "hum", "hmm", "mmh", "mm", "bah", "beuh", "eh ben", "ben là"],
    "en": ["uh", "um", "uhm", "umm", "erm", "er", "hmm", "mm", "mhm", "ah"],
}
ALL_FILLERS = sorted({f for v in FILLERS.values() for f in v} | {"euh", "uh", "um"}, key=len, reverse=True)

_FILLER_RE = re.compile(
    r"(?<![\w'’-])(?:" + "|".join(re.escape(f) for f in ALL_FILLERS) + r")(?:[.…]{1,3})?(?![\w'’-])\s*,?",
    re.IGNORECASE,
)
# Répétition d'un même mot : « le le », « je, je »
_REPEAT_WORD = re.compile(r"\b(\w+(?:['’]\w+)?)(?:[\s,]+\1\b)+", re.IGNORECASE)
# Faux départ de 2 à 4 mots répété : « on va, on va faire »
_REPEAT_PHRASE = re.compile(r"\b((?:\w+['’]?\s+){1,3}\w+)[,\s—–-]+\1\b", re.IGNORECASE)

# Mots dont la répétition est souvent volontaire (« très très », « non non »)
_KEEP_REPEAT = {"très", "non", "oui", "nous", "vous", "very", "no", "yes", "bye", "bien", "vite",
                "so", "really", "that", "had"}  # « nous nous sommes », « had had » sont grammaticaux


def _dedupe_words(text: str) -> str:
    def repl(m: re.Match) -> str:
        w = m.group(1)
        if w.lower() in _KEEP_REPEAT or w.isdigit():
            return m.group(0)
        return w
    return _REPEAT_WORD.sub(repl, text)


def _tidy(text: str) -> str:
    t = re.sub(r"\s+", " ", text)
    t = re.sub(r"\s+([,.;:!?…])", r"\1", t)
    t = re.sub(r",\s*([,.;:!?…])", r"\1", t)          # « , . » → « . »
    t = re.sub(r"^[\s,;:]+", "", t)
    t = re.sub(r"([.!?…])\s*,", r"\1", t)
    t = t.strip()
    # Majuscule en début de phrase
    t = re.sub(r"(^|[.!?…]\s+)([a-zàâäéèêëîïôöùûüç])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t


_FILLER_ALT = "|".join(re.escape(f) for f in ALL_FILLERS)
# « X, euh, Y » → « X, Y » : on garde une virgule (pause réelle de l'orateur)
_FILLER_BETWEEN_COMMAS = re.compile(r"(\w+)\s*,\s*(?:(?:" + _FILLER_ALT + r")(?![\w'’-])[.…]*\s*,\s*)+",
                                    re.IGNORECASE)
# Après ces mots, la phrase continue : la virgule venait seulement de l'hésitation.
_GLUE = {"que", "qu", "de", "du", "des", "le", "la", "les", "un", "une", "à", "au", "aux", "et", "ou", "pour",
         "avec", "dans", "sur", "par", "en", "est", "sont", "the", "a", "an", "of", "to", "with", "and", "or",
         "for", "in", "on", "at", "is", "are", "about", "that", "my", "your", "our", "this"}


def _comma_filler(m: re.Match) -> str:
    w = m.group(1)
    return f"{w} " if w.lower() in _GLUE else f"{w}, "


def clean_text(text: str, language: str = "") -> str:
    if not text:
        return ""
    t = _FILLER_BETWEEN_COMMAS.sub(_comma_filler, text)
    t = _FILLER_RE.sub(" ", t)
    t = _REPEAT_PHRASE.sub(lambda m: m.group(1), t)
    t = _dedupe_words(t)
    return _tidy(t)


def french_typography(text: str) -> str:
    """Espaces insécables avant ; ! ? : (usage québécois/français)."""
    t = re.sub(r"\s*([;!?])", " \\1", text)
    t = re.sub(r"(?<!\d)\s*:(?!\d)", " :", t)   # pas dans 10:30
    t = re.sub(r"«\s*", "« ", t)
    t = re.sub(r"\s*»", " »", t)
    return t


VERBATIM_PROMPT = {
    "fr": "Euh, bon, alors, hum, on va commencer. Euh, je, je pense que… hum, oui.",
    "en": "Um, so, uh, let's get started. Uh, I, I think that… um, yes.",
}
