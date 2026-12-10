"""Attribution « qui parle » sur une entrée mono.

1. Compare l'énoncé aux voix enregistrées dans le cerveau (conférenciers connus).
2. Sinon, aux voix inconnues déjà entendues dans la session.
3. Sinon, crée « Question de la salle N ».
Les énoncés trop courts (< 1,2 s) gardent l'intervenant précédent : une
empreinte sur si peu de son n'est pas fiable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from transcr8.session import Session, Speaker
from transcr8.speakers.embedder import cosine

MIN_DURATION = 1.2


@dataclass
class Cluster:
    sid: str
    centroid: np.ndarray
    count: int = 1
    voice_id: str = ""

    def update(self, e: np.ndarray, max_weight: int = 50) -> None:
        w = min(self.count, max_weight)
        c = self.centroid * w + e
        self.centroid = (c / np.linalg.norm(c)).astype(np.float32)
        self.count += 1


@dataclass
class Voice:
    voice_id: str
    embedding: np.ndarray
    name: str
    role: str = ""
    organization: str = ""


@dataclass
class SpeakerIdentifier:
    session: Session
    voices: list[Voice] = field(default_factory=list)
    voice_threshold: float = 0.45
    cluster_threshold: float = 0.55
    unknown_label: str = "Question de la salle"
    number_unknowns: bool = True
    clusters: list[Cluster] = field(default_factory=list)
    last_sid: str = ""

    def _unknown_count(self) -> int:
        return sum(1 for s in self.session.speakers.values() if s.id.startswith("salle"))

    def _session_speaker_for_voice(self, v: Voice) -> str:
        sid = "voix_" + v.voice_id
        if sid not in self.session.speakers:
            self.session.add_speaker(Speaker(sid, v.name, v.role, v.organization, voice_id=v.voice_id))
        return sid

    def identify(self, emb: np.ndarray | None, duration: float) -> str:
        if emb is None or (duration < MIN_DURATION and self.last_sid):
            return self.last_sid or self._new_unknown(emb)
        # 1. voix enregistrées (+ leur cluster de session, adapté à la chaîne audio)
        best_v, best_vs = None, -1.0
        for v in self.voices:
            s = cosine(emb, v.embedding)
            cl = self._cluster_of("voix_" + v.voice_id)
            if cl is not None:
                s = max(s, cosine(emb, cl.centroid))
            if s > best_vs:
                best_v, best_vs = v, s
        if best_v is not None and best_vs >= self.voice_threshold:
            sid = self._session_speaker_for_voice(best_v)
            cl = self._cluster_of(sid)
            if cl is None:
                self.clusters.append(Cluster(sid, emb, voice_id=best_v.voice_id))
            else:
                cl.update(emb)
            self.last_sid = sid
            return sid
        # 2. voix déjà entendues dans la session
        best_c, best_cs = None, -1.0
        for c in self.clusters:
            if c.voice_id:
                continue
            s = cosine(emb, c.centroid)
            if s > best_cs:
                best_c, best_cs = c, s
        if best_c is not None and best_cs >= self.cluster_threshold:
            best_c.update(emb)
            self.last_sid = best_c.sid
            return best_c.sid
        # 3. nouvelle voix
        return self._new_unknown(emb)

    def _new_unknown(self, emb: np.ndarray | None) -> str:
        n = self._unknown_count() + 1
        sid = f"salle{n}"
        while sid in self.session.speakers:
            n += 1
            sid = f"salle{n}"
        label = f"{self.unknown_label} {n}" if self.number_unknowns else self.unknown_label
        self.session.add_speaker(Speaker(sid, label, is_unknown=True))
        if emb is not None:
            self.clusters.append(Cluster(sid, emb))
        self.last_sid = sid
        return sid

    def _cluster_of(self, sid: str) -> Cluster | None:
        return next((c for c in self.clusters if c.sid == sid), None)

    def centroid(self, sid: str) -> np.ndarray | None:
        c = self._cluster_of(sid)
        return None if c is None else c.centroid

    def merge(self, keep: str, absorb: str) -> None:
        a, b = self._cluster_of(keep), self._cluster_of(absorb)
        if b is None:
            return
        if a is None:
            b.sid = keep
        else:
            c = a.centroid * a.count + b.centroid * b.count
            a.centroid = (c / np.linalg.norm(c)).astype(np.float32)
            a.count += b.count
            self.clusters.remove(b)

    # ---------- persistance avec la session ----------
    def save(self, directory: Path) -> None:
        if not self.clusters:
            return
        np.savez(directory / "voix_session.npz",
                 sids=np.array([c.sid for c in self.clusters]),
                 voice_ids=np.array([c.voice_id for c in self.clusters]),
                 counts=np.array([c.count for c in self.clusters]),
                 centroids=np.stack([c.centroid for c in self.clusters]))

    def load(self, directory: Path) -> None:
        p = directory / "voix_session.npz"
        if not p.exists():
            return
        d = np.load(p)
        self.clusters = [Cluster(str(s), c, int(n), str(v))
                         for s, v, n, c in zip(d["sids"], d["voice_ids"], d["counts"], d["centroids"])]
