"""Le « cerveau » de Transcr8, conservé localement d'une session à l'autre.

- Voix enregistrées (empreintes + fiche + preuve de consentement)
- Lexiques (médical, juridique, par client…) activables par session
- Corrections apprises (« zarelto » → « Xarelto »)
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np

from transcr8.config import app_support_dir


@dataclass
class VoiceRecord:
    id: str
    name: str
    role: str = ""
    organization: str = ""
    spelled: str = ""
    consent: bool = False
    consent_text: str = ""
    created: str = ""
    expires: str = ""            # AAAA-MM-JJ ; vide = pas d'expiration
    source_file: str = ""
    quality: dict = field(default_factory=dict)
    languages: list[str] = field(default_factory=list)

    def expired(self, today: date | None = None) -> bool:
        if not self.expires:
            return False
        return (today or date.today()) > date.fromisoformat(self.expires)


class Brain:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else app_support_dir() / "cerveau"
        (self.root / "voix").mkdir(parents=True, exist_ok=True)
        self.file = self.root / "cerveau.json"
        self._lock = threading.RLock()
        self.voices: dict[str, VoiceRecord] = {}
        self.lexicons: dict[str, list[str]] = {}
        self.corrections: dict[str, str] = {}
        self.load()

    # ---------- persistance ----------
    def load(self) -> None:
        if not self.file.exists():
            self.lexicons = {"Général": []}
            return
        d = json.loads(self.file.read_text("utf-8"))
        self.voices = {k: VoiceRecord(**v) for k, v in d.get("voices", {}).items()}
        self.lexicons = d.get("lexicons", {"Général": []})
        self.corrections = d.get("corrections", {})

    def save(self) -> None:
        with self._lock:
            data = {"version": 1,
                    "voices": {k: asdict(v) for k, v in self.voices.items()},
                    "lexicons": self.lexicons,
                    "corrections": self.corrections}
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.file)

    # ---------- voix ----------
    def add_voice(self, rec: VoiceRecord, embedding: np.ndarray, audio_file: Path | None = None) -> VoiceRecord:
        with self._lock:
            rec.id = rec.id or uuid.uuid4().hex[:12]
            rec.created = rec.created or datetime.now().isoformat(timespec="seconds")
            np.save(self.root / "voix" / f"{rec.id}.npy", embedding.astype(np.float32))
            if audio_file and Path(audio_file).exists():
                # conservé comme preuve du consentement enregistré
                dst = self.root / "voix" / f"{rec.id}{Path(audio_file).suffix.lower()}"
                shutil.copy2(audio_file, dst)
                rec.source_file = dst.name
            self.voices[rec.id] = rec
            for part in [rec.name] + rec.name.split():
                if len(part) > 2:
                    self.add_terms("Noms des intervenants", [part])
            self.save()
        return rec

    def embedding(self, voice_id: str) -> np.ndarray | None:
        p = self.root / "voix" / f"{voice_id}.npy"
        return np.load(p) if p.exists() else None

    def delete_voice(self, voice_id: str) -> None:
        """Suppression complète (droit à l'effacement)."""
        with self._lock:
            self.voices.pop(voice_id, None)
            for p in (self.root / "voix").glob(f"{voice_id}.*"):
                p.unlink()
            self.save()

    def purge_expired(self) -> list[str]:
        gone = [v.name for v in self.voices.values() if v.expired()]
        for vid in [k for k, v in self.voices.items() if v.expired()]:
            self.delete_voice(vid)
        return gone

    def active_voices(self) -> list[tuple[VoiceRecord, np.ndarray]]:
        out = []
        for v in self.voices.values():
            if v.expired():
                continue
            e = self.embedding(v.id)
            if e is not None:
                out.append((v, e))
        return out

    # ---------- lexiques ----------
    def add_terms(self, lexicon: str, terms: list[str]) -> int:
        with self._lock:
            lst = self.lexicons.setdefault(lexicon, [])
            known = {t.lower() for t in lst}
            added = 0
            for t in terms:
                t = t.strip()
                if t and t.lower() not in known:
                    lst.append(t)
                    known.add(t.lower())
                    added += 1
            self.save()
            return added

    def import_lexicon(self, lexicon: str, path: Path) -> int:
        return self.add_terms(lexicon, read_terms(Path(path)))

    def terms_for(self, lexicons: list[str]) -> list[str]:
        out: list[str] = list(self.lexicons.get("Noms des intervenants", []))
        for name in lexicons:
            out.extend(self.lexicons.get(name, []))
        return list(dict.fromkeys(out))

    # ---------- corrections apprises ----------
    def learn(self, wrong: str, right: str) -> None:
        if wrong.strip() and right.strip() and wrong.strip() != right.strip():
            with self._lock:
                self.corrections[wrong.strip()] = right.strip()
                self.save()

    def forget(self, wrong: str) -> None:
        with self._lock:
            self.corrections.pop(wrong, None)
            self.save()

    def apply_corrections(self, text: str) -> str:
        for wrong, right in sorted(self.corrections.items(), key=lambda kv: -len(kv[0])):
            text = re.sub(r"(?<!\w)" + re.escape(wrong) + r"(?!\w)", right, text, flags=re.IGNORECASE)
        return text


def read_terms(path: Path) -> list[str]:
    """Importe une liste de termes : .txt, .csv, .xlsx, .docx (un terme par ligne/cellule)."""
    ext = path.suffix.lower()
    terms: list[str] = []
    if ext in (".txt", ".md"):
        terms = path.read_text("utf-8", errors="ignore").splitlines()
    elif ext == ".csv":
        with open(path, newline="", encoding="utf-8", errors="ignore") as f:
            for row in csv.reader(f):
                if row:
                    terms.append(row[0])
    elif ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                if row and row[0]:
                    terms.append(str(row[0]))
    elif ext == ".docx":
        import docx
        terms = [p.text for p in docx.Document(str(path)).paragraphs]
    else:
        raise ValueError(f"Format non pris en charge : {ext}")
    return [t.strip() for t in terms if t and t.strip() and not t.strip().startswith("#")]
