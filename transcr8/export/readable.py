"""Aération du texte pour une lecture facile.

Règles :
- une phrase n'est jamais coupée ;
- nouveau paragraphe après une pause de l'orateur (> 2 s) ;
- nouveau paragraphe après 3 phrases ou ~380 caractères, à la fin d'une phrase ;
- chaque changement d'intervenant ouvre un nouveau bloc avec son nom.
"""
from __future__ import annotations

import re

PAUSE_BREAK = 2.0
MAX_SENTENCES = 3
MAX_CHARS = 380

_SENT_SPLIT = re.compile(r"(?<=[.!?…»])\s+(?=[«\"“A-ZÀ-ÖØ-Ý0-9])")


_ABBREV = {"dr", "dre", "m", "mm", "mme", "mmes", "mlle", "me", "pr", "pre", "st", "ste", "etc", "p", "no",
           "vol", "art", "env", "mr", "mrs", "ms", "prof", "vs", "inc", "ltée", "ltd", "co", "jr", "sr"}


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    for piece in (p.strip() for p in _SENT_SPLIT.split(text.strip())):
        if not piece:
            continue
        if out:
            last = out[-1].rsplit(None, 1)[-1].rstrip(".").lower()
            if out[-1].endswith(".") and (last in _ABBREV or (len(last) == 1 and last.isalpha())):
                out[-1] += " " + piece     # « Dr. Tremblay », « J. Bélanger »
                continue
        out.append(piece)
    return out


class Paragrapher:
    """Reçoit les passages d'un même intervenant, dans l'ordre, et produit des paragraphes."""

    def __init__(self):
        self.blocks: list[list[tuple[str, bool]]] = []
        self.starts: list[float] = []
        self.keys: list[list[str]] = []       # id du passage d'origine de chaque phrase
        self._n = 0
        self._chars = 0
        self._last_end: float | None = None

    def _new(self, start: float) -> None:
        self.blocks.append([])
        self.keys.append([])
        self.starts.append(start)
        self._n = self._chars = 0

    def add(self, text: str, start: float, end: float, flagged: bool = False, key: str = "") -> None:
        if not self.blocks or (self._last_end is not None and start - self._last_end > PAUSE_BREAK):
            self._new(start)
        for sent in split_sentences(text):
            if self._n >= MAX_SENTENCES or (self._chars + len(sent) > MAX_CHARS and self._n > 0):
                self._new(start)
            self.blocks[-1].append((sent, flagged))
            self.keys[-1].append(key)
            self._n += 1 if re.search(r"[.!?…]$", sent) else 0
            self._chars += len(sent) + 1
        self._last_end = end
