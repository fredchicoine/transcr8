"""Style maison du client, appliqué au texte à l'export (jamais à l'enregistrement).

Chaque client a ses préférences : « Dr » ou « docteur », « 14 h 30 » ou « 14:30 »,
guillemets français ou anglais, espace dans « 1 000 » et « 50 % ». Les règles sont
retenues par client dans les réglages et proposées à la prochaine exportation.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

NBSP = " "   # espace insécable : « 14 h 30 » et « 50 % » ne se coupent pas en fin de ligne


@dataclass
class HouseStyle:
    titles: str = "keep"     # keep | short (Dr, Dre, Pr, M., Mme) | long (docteur, docteure…)
    hours: str = "keep"      # keep | fr (14 h 30) | colon (14:30) | compact (14h30)
    quotes: str = "keep"     # keep | fr (« ») | en (“ ”) | straight (")
    thousands: str = "keep"  # keep | space (1 000) | none (1000) | comma (1,000)
    percent: str = "keep"    # keep | space (50 %) | tight (50%)

    def is_neutral(self) -> bool:
        return all(v == "keep" for v in asdict(self).values())

    @classmethod
    def from_dict(cls, d: dict | None) -> "HouseStyle":
        d = d or {}
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def to_dict(self) -> dict:
        return asdict(self)

    def apply(self, text: str) -> str:
        if not text or self.is_neutral():
            return text
        t = text
        t = _titles(t, self.titles)
        t = _hours(t, self.hours)
        t = _quotes(t, self.quotes)
        t = _thousands(t, self.thousands)
        t = _percent(t, self.percent)
        return t


CHOICES = {
    "titles": [("keep", "Tel que dit"), ("short", "Abrégés : Dr, Dre, Pr, M., Mme"),
               ("long", "Au long : docteur, docteure, professeur…")],
    "hours": [("keep", "Telles que transcrites"), ("fr", "14 h 30"), ("colon", "14:30"), ("compact", "14h30")],
    "quotes": [("keep", "Tels que transcrits"), ("fr", "« guillemets français »"), ("en", "“English quotes”"),
               ("straight", "\"droits\"")],
    "thousands": [("keep", "Tels que transcrits"), ("space", "1 000 000"), ("none", "1000000"),
                  ("comma", "1,000,000")],
    "percent": [("keep", "Tel que transcrit"), ("space", "50 %"), ("tight", "50%")],
}
LABELS = {"titles": "Titres", "hours": "Heures", "quotes": "Guillemets", "thousands": "Grands nombres",
          "percent": "Pourcentages"}


# ---------- titres ----------
_LONG = {"Dr": "docteur", "Dre": "docteure", "Pr": "professeur", "Pre": "professeure",
         "M.": "monsieur", "Mme": "madame", "Me": "maître"}
_SHORT = {v: k for k, v in _LONG.items()}
_NAME = r"(?=\s+[A-ZÀ-Ý])"   # seulement devant un nom propre : « le docteur Tremblay », pas « un docteur »


def _titles(t: str, mode: str) -> str:
    if mode == "short":
        for long, short in _SHORT.items():
            t = re.sub(rf"\b{long}\b{_NAME}", short, t)
            t = re.sub(rf"\b{long.capitalize()}\b{_NAME}", short, t)
        t = re.sub(r"\bDr\.(?=\s)", "Dr", t)
    elif mode == "long":
        t = re.sub(r"\bDr\.(?=\s)", "Dr", t)
        for short, long in _LONG.items():
            esc = re.escape(short)
            end = "" if short.endswith(".") else r"\b"
            # en début de phrase : majuscule (« Docteur Tremblay a dit… »)
            t = re.sub(rf"(^|[.!?…]\s+){esc}{end}{_NAME}", lambda m, lg=long: m.group(1) + lg.capitalize(), t)
            t = re.sub(rf"(?<![\w.]){esc}{end}{_NAME}", long, t)
    return t


# ---------- heures ----------
_HOUR = re.compile(r"\b([01]?\d|2[0-3])\s*(?:h|H|:)\s*([0-5]\d)\b|\b([01]?\d|2[0-3])\s*h(?![\w])")


def _hours(t: str, mode: str) -> str:
    if mode == "keep":
        return t

    def rep(m: re.Match) -> str:
        if m.group(3) is not None:            # « 14 h » sans minutes
            h, mn = m.group(3), None
        else:
            h, mn = m.group(1), m.group(2)
        if mode == "fr":
            return f"{h}{NBSP}h" + (f"{NBSP}{mn}" if mn else "")
        if mode == "compact":
            return f"{h}h" + (mn or "")
        return f"{h}:{mn or '00'}"           # colon
    return _HOUR.sub(rep, t)


# ---------- guillemets ----------
_QUOTED = re.compile(r"«\s*(.+?)\s*»|“(.+?)”|\"(.+?)\"")


def _quotes(t: str, mode: str) -> str:
    if mode == "keep":
        return t

    def rep(m: re.Match) -> str:
        inner = next(g for g in m.groups() if g is not None)
        if mode == "fr":
            return f"«{NBSP}{inner}{NBSP}»"
        if mode == "en":
            return f"“{inner}”"
        return f"\"{inner}\""
    return _QUOTED.sub(rep, t)


# ---------- nombres ----------
_NUM = re.compile(r"(?<![\d.,:])(\d{1,3}(?:[   ,]\d{3})+|\d{5,})(?![\d:]|[.,]\d)")


def _thousands(t: str, mode: str) -> str:
    if mode == "keep":
        return t

    def rep(m: re.Match) -> str:
        raw = m.group(1)
        if "," in raw and mode != "comma" and not re.fullmatch(r"\d{1,3}(,\d{3})+", raw):
            return raw
        digits = re.sub(r"\D", "", raw)
        if mode == "none":
            return digits
        sep = NBSP if mode == "space" else ","
        out = ""
        while len(digits) > 3:
            out = sep + digits[-3:] + out
            digits = digits[:-3]
        return digits + out
    # les années (1998, 2026) ont 4 chiffres et ne sont jamais touchées
    return _NUM.sub(rep, t)


def _percent(t: str, mode: str) -> str:
    if mode == "space":
        return re.sub(r"(\d)\s*%", rf"\1{NBSP}%", t)
    if mode == "tight":
        return re.sub(r"(\d)[\s ]+%", r"\1%", t)
    return t
