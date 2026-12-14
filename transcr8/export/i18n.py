"""Langue des documents exportés (titres, mentions, marqueurs) : fr ou en.

Le texte transcrit n'est jamais traduit : seuls les éléments ajoutés par Transcr8 le sont.
"""
from __future__ import annotations

import re

LANG = "fr"

_EN = {
    "Durée": "Duration",
    "Client": "Client",
    "Lieu": "Venue",
    "Date": "Date",
    "INTERVENANTS": "SPEAKERS",
    "Intervenant": "Speaker",
    "par Captiv8": "by Captiv8",
    "Transcr8 par Captiv8": "Transcr8 by Captiv8",
    "Transcription réalisée avec Transcr8 par Captiv8 · captiv8.live":
        "Transcribed with Transcr8 by Captiv8 · captiv8.live",
    # marqueurs
    "Début période de questions": "Q&A begins",
    "Fin période de questions": "Q&A ends",
    "Pause": "Break",
    "Reprise": "Resume",
    "Conférencier suivant": "Next speaker",
    "⚠ Perte de signal": "⚠ Signal lost",
}
_UNKNOWN = re.compile(r"^Question de la salle(?:\s+(\d+))?$")


def set_lang(lang: str | None) -> None:
    global LANG
    LANG = "en" if (lang or "").lower().startswith("en") else "fr"


def L(fr: str) -> str:
    return _EN.get(fr, fr) if LANG == "en" else fr


def name(n: str) -> str:
    """Traduit les noms automatiques (« Question de la salle 3 ») ; les vrais noms restent."""
    if LANG != "en":
        return n
    m = _UNKNOWN.match(n.strip())
    if m:
        return "Question from the floor" + (f" {m.group(1)}" if m.group(1) else "")
    return n
