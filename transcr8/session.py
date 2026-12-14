"""Modèle de session : segments, intervenants, marqueurs, sauvegarde continue."""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from transcr8.asr.cleanup import clean_text, french_typography


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float = 1.0


@dataclass
class Segment:
    start: float
    end: float
    text: str                       # verbatim (avec « euh »)
    speaker: str = ""               # id d'intervenant de session
    language: str = ""
    confidence: float = 0.0         # avg_logprob ramené entre 0 et 1
    flagged: bool = False           # passage incertain à vérifier
    words: list[Word] = field(default_factory=list)
    edited: bool = False
    final: bool = False             # issu de la passe finale
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def display(self, mode: str) -> str:
        t = clean_text(self.text, self.language) if mode == "epure" else self.text.strip()
        return french_typography(t) if self.language == "fr" else t


@dataclass
class Marker:
    time: float
    label: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])


@dataclass
class Speaker:
    id: str
    name: str
    role: str = ""
    organization: str = ""
    voice_id: str = ""              # empreinte du cerveau, si reconnue
    is_unknown: bool = False

    def label(self, with_role: bool = False) -> str:
        if with_role and (self.role or self.organization):
            extra = ", ".join(x for x in (self.role, self.organization) if x)
            return f"{self.name} ({extra})"
        return self.name


STATE_RECORDING = "recording"
STATE_STOPPED = "stopped"
STATE_FINAL = "final"


class Session:
    FILE = "session.json"

    def __init__(self, directory: Path, title: str = "", client: str = "", place: str = ""):
        self.dir = Path(directory)
        self.title = title
        self.client = client
        self.place = place
        self.created = datetime.now().isoformat(timespec="seconds")
        self.state = STATE_STOPPED
        self.duration = 0.0
        self.language = "auto"
        self.lexicons: list[str] = []
        self.segments: list[Segment] = []
        self.markers: list[Marker] = []
        self.speakers: dict[str, Speaker] = {}
        self._lock = threading.RLock()
        self._last_save = 0.0

    # ---------- intervenants ----------
    def speaker(self, sid: str) -> Speaker | None:
        return self.speakers.get(sid)

    def add_speaker(self, sp: Speaker) -> Speaker:
        with self._lock:
            self.speakers[sp.id] = sp
        self.save()
        return sp

    def rename_speaker(self, sid: str, name: str, role: str = "", org: str = "") -> None:
        with self._lock:
            sp = self.speakers[sid]
            sp.name, sp.role, sp.organization = name, role, org
            sp.is_unknown = False
        self.save(force=True)

    @staticmethod
    def _pattern(find: str, case: bool, whole: bool):
        import re
        pat = re.escape(find.strip())
        if whole:
            pat = rf"(?<!\w){pat}(?!\w)"
        return re.compile(pat, 0 if case else re.IGNORECASE)

    def count_matches(self, find: str, case: bool = False, whole: bool = True) -> int:
        if not find.strip():
            return 0
        rx = self._pattern(find, case, whole)
        return sum(len(rx.findall(s.text)) for s in self.segments)

    def replace_all(self, find: str, repl: str, case: bool = False, whole: bool = True) -> int:
        """Remplace partout dans le texte verbatim (l'épuré suit). Retourne le nombre de remplacements."""
        if not find.strip():
            return 0
        rx = self._pattern(find, case, whole)
        n = 0
        with self._lock:
            for s in self.segments:
                new, k = rx.subn(repl.replace("\\", "\\\\"), s.text)
                if k:
                    s.text, s.edited, n = new, True, n + k
        self.save(force=True)
        return n

    def merge_speakers(self, keep: str, absorb: str) -> None:
        """Fusionne deux intervenants (quand une même personne a été séparée)."""
        with self._lock:
            for s in self.segments:
                if s.speaker == absorb:
                    s.speaker = keep
            self.speakers.pop(absorb, None)
        self.save(force=True)

    def used_speakers(self) -> list[Speaker]:
        seen, out = set(), []
        for s in sorted(self.segments, key=lambda x: x.start):
            if s.speaker not in seen and s.speaker in self.speakers:
                seen.add(s.speaker)
                out.append(self.speakers[s.speaker])
        return out

    # ---------- contenu ----------
    def add_segment(self, seg: Segment) -> None:
        with self._lock:
            self.segments.append(seg)
            self.duration = max(self.duration, seg.end)
        self.save()

    def replace_segments(self, segs: list[Segment]) -> None:
        with self._lock:
            self.segments = sorted(segs, key=lambda s: s.start)
        self.save(force=True)

    def add_marker(self, t: float, label: str) -> Marker:
        m = Marker(t, label)
        with self._lock:
            self.markers.append(m)
        self.save(force=True)
        return m

    def timeline(self) -> list[Segment | Marker]:
        items: list = list(self.segments) + list(self.markers)
        return sorted(items, key=lambda x: x.start if isinstance(x, Segment) else x.time)

    def find_segment(self, sid: str) -> Segment | None:
        return next((s for s in self.segments if s.id == sid), None)

    # ---------- persistance ----------
    def to_dict(self) -> dict:
        with self._lock:
            return {
                "app": "Transcr8", "version": 1,
                "title": self.title, "client": self.client, "place": self.place,
                "created": self.created, "state": self.state, "duration": self.duration,
                "language": self.language, "lexicons": self.lexicons,
                "speakers": [asdict(s) for s in self.speakers.values()],
                "markers": [asdict(m) for m in self.markers],
                "segments": [asdict(s) for s in self.segments],
            }

    def save(self, force: bool = False) -> None:
        """Écriture atomique ; limitée à une fois par seconde sauf si forcée."""
        now = time.monotonic()
        if not force and now - self._last_save < 1.0:
            return
        self._last_save = now
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / (self.FILE + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.dir / self.FILE)

    @classmethod
    def load(cls, directory: Path) -> "Session":
        d = json.loads((Path(directory) / cls.FILE).read_text("utf-8"))
        s = cls(Path(directory), d.get("title", ""), d.get("client", ""), d.get("place", ""))
        s.created = d.get("created", s.created)
        s.state = d.get("state", STATE_STOPPED)
        s.duration = d.get("duration", 0.0)
        s.language = d.get("language", "auto")
        s.lexicons = d.get("lexicons", [])
        s.speakers = {x["id"]: Speaker(**x) for x in d.get("speakers", [])}
        s.markers = [Marker(**m) for m in d.get("markers", [])]
        segs = []
        for x in d.get("segments", []):
            words = [Word(**w) for w in x.pop("words", [])]
            segs.append(Segment(words=words, **x))
        s.segments = segs
        return s

    @staticmethod
    def find_interrupted(root: Path) -> list[Path]:
        """Sessions restées en état « enregistrement » (plantage, panne)."""
        out = []
        if not root.exists():
            return out
        for p in root.glob("*/" + Session.FILE):
            try:
                if json.loads(p.read_text("utf-8")).get("state") == STATE_RECORDING:
                    out.append(p.parent)
            except Exception:
                pass
        return out


def new_session_dir(root: Path, title: str) -> Path:
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip() or "Session"
    return Path(root) / f"{datetime.now():%Y-%m-%d_%Hh%M} - {safe}"
