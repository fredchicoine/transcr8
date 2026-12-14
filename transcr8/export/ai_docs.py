"""Résumé et traduction faits sur le Mac, avec le modèle de langue local (transcr8.llm).

- Résumé : points clés et décisions viennent du modèle. La liste des questions de la salle est
  extraite directement de la transcription, sans modèle, donc mot pour mot.
- Traduction FR ↔ EN : segment par segment, pour garder les intervenants et les timecodes. Les
  documents traduits (PDF, Word, SRT…) passent par les mêmes exportations que l'original.

Les deux documents portent la mention « généré automatiquement, à vérifier ».
"""
from __future__ import annotations

import copy
import threading
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from transcr8.export.writers import ExportOptions, Paragraph, build, tc
from transcr8.llm import Backend
from transcr8.session import Marker, Session

QA_START, QA_END = "Début période de questions", "Fin période de questions"
CHUNK = 6000          # caractères de transcription par appel au modèle
Progress = Callable[[int, int], None]


@dataclass
class Summary:
    key_points: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    questions: list[tuple[float, str, str]] = field(default_factory=list)   # (temps, qui, question)


# ---------------------------------------------------------------- questions (sans modèle)
def questions_from_floor(session: Session, mode: str = "epure") -> list[tuple[float, str, str]]:
    """Questions posées par la salle : interventions de voix inconnues, ou pendant la période de
    questions, qui contiennent une phrase interrogative."""
    out = []
    in_qa = False
    for b in build(session, ExportOptions(mode=mode, speaker_roles=False)):
        if isinstance(b, Marker):
            if b.label in (QA_START, "Q&A begins"):
                in_qa = True
            elif b.label in (QA_END, "Q&A ends"):
                in_qa = False
            continue
        sp = session.speaker(b.speaker_id)
        if not (in_qa or (sp and sp.is_unknown)):
            continue
        text = " ".join(t for t, _ in b.parts)
        qs = [q.strip() for q in re.findall(r"[^.!?…]*\?", text) if len(q.strip()) > 8]
        if qs:
            out.append((b.start, b.speaker, " ".join(qs)))
    return out


# ---------------------------------------------------------------- transcription pour le modèle
def _plain(session: Session) -> list[str]:
    lines = []
    for b in build(session, ExportOptions(mode="epure", speaker_roles=True)):
        if isinstance(b, Paragraph):
            lines.append(f"{b.speaker} : " + " ".join(t for t, _ in b.parts))
        elif isinstance(b, Marker):
            lines.append(f"[{b.label}]")
    return lines


def _chunks(lines: list[str], size: int = CHUNK) -> list[str]:
    out, cur = [], ""
    for ln in lines:
        while len(ln) > size:                    # très longue intervention : coupée
            out.append(cur + ln[:size]) if cur else out.append(ln[:size])
            cur, ln = "", ln[size:]
        if len(cur) + len(ln) > size and cur:
            out.append(cur)
            cur = ""
        cur += ln + "\n"
    if cur.strip():
        out.append(cur)
    return out


def _bullets(text: str) -> list[str]:
    items = []
    for ln in text.splitlines():
        ln = re.sub(r"^\s*(?:[-*•–]|\d+[.)])\s*", "", ln).strip()
        if ln and not ln.endswith(":") and ln.lower() not in ("aucune", "aucun", "none", "rien", "n/a"):
            items.append(ln)
    return items


SYS = {
    "fr": ("Tu résumes fidèlement la transcription d'une conférence. N'invente rien : écris seulement "
           "ce qui est dit. Réponds en français, en courtes puces commençant par « - »."),
    "en": ("You faithfully summarize a conference transcript. Invent nothing: write only what is said. "
           "Answer in English, in short bullet points starting with \"- \"."),
}
ASK_POINTS = {"fr": "Points clés de cet extrait (5 au plus) :\n\n", "en": "Key points of this excerpt (5 at most):\n\n"}
ASK_MERGE = {
    "fr": ("Voici les points clés de toute la conférence, extrait par extrait. Regroupe-les en 6 à 10 "
           "puces, sans répétition, dans l'ordre de la conférence :\n\n"),
    "en": ("Here are the key points of the whole conference, excerpt by excerpt. Merge them into 6 to 10 "
           "bullets, without repetition, in the order of the conference:\n\n"),
}
ASK_DECISIONS = {
    "fr": ("Liste les décisions prises, les engagements et les suivis annoncés dans cet extrait. "
           "S'il n'y en a pas, réponds seulement « aucune ».\n\n"),
    "en": ("List the decisions, commitments and follow-ups announced in this excerpt. "
           "If there are none, answer only \"none\".\n\n"),
}


def summarize(session: Session, backend: Backend, lang: str = "fr", progress: Progress | None = None) -> Summary:
    lang = "en" if lang == "en" else "fr"
    chunks = _chunks(_plain(session))
    total = len(chunks) * 2 + 1
    step = 0
    points, decisions = [], []
    for ch in chunks:
        points += _bullets(backend.chat(SYS[lang], ASK_POINTS[lang] + ch, 400))
        step += 1
        progress and progress(step, total)
        decisions += _bullets(backend.chat(SYS[lang], ASK_DECISIONS[lang] + ch, 300))
        step += 1
        progress and progress(step, total)
    if len(chunks) > 1 and points:
        points = _bullets(backend.chat(SYS[lang], ASK_MERGE[lang] + "\n".join("- " + p for p in points), 700))
    progress and progress(total, total)
    seen, uniq = set(), []
    for d in decisions:
        k = d.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(d)
    return Summary(points, uniq, questions_from_floor(session))


def write_summary(session: Session, summ: Summary, base: Path, lang: str = "fr") -> list[Path]:
    en = lang == "en"
    title = ("Summary — " if en else "Résumé — ") + (session.title or "Transcription")
    note = ("Automatic summary made on this computer. Check it against the transcript before sending."
            if en else "Résumé automatique fait sur cet ordinateur. Vérifiez-le avec la transcription avant de l'envoyer.")
    heads = (("Key points", "Decisions and follow-ups", "Questions from the floor", "None noted.")
             if en else ("Points clés", "Décisions et suivis", "Questions de la salle", "Aucune relevée."))
    sections = [
        (heads[0], summ.key_points),
        (heads[1], summ.decisions),
        (heads[2], [f"[{tc(t)}] {who} : {q}" for t, who, q in summ.questions]),
    ]
    stem = base.parent / (("Summary - " if en else "Résumé - ") + base.name.replace("Transcription - ", ""))
    txt = stem.with_suffix(".txt")
    lines = [title, note, ""]
    for h, items in sections:
        lines += [h.upper(), *(f"- {i}" for i in items or [heads[3]]), ""]
    txt.write_text("\n".join(lines), encoding="utf-8")
    out = [txt]
    try:
        from docx import Document
        doc = Document()
        doc.add_heading(title, 0)
        doc.add_paragraph().add_run(note).italic = True
        for h, items in sections:
            doc.add_heading(h, 1)
            for i in items or [heads[3]]:
                doc.add_paragraph(i, style="List Bullet")
        p = stem.with_suffix(".docx")
        doc.save(p)
        out.append(p)
    except ImportError:
        pass
    return out


# ---------------------------------------------------------------- traduction
LANG_NAME = {"fr": ("français", "French"), "en": ("anglais", "English")}
BATCH = 12


def _tr_prompt(target: str) -> str:
    name = LANG_NAME[target][1]
    return (f"You are a professional conference translator. Translate each numbered line into {name}. "
            "Keep the numbering exactly (\"N| text\"), one line per number, same order. Keep proper names, "
            "numbers and acronyms. Translate faithfully; do not summarize, add or explain anything.")


def _parse_numbered(text: str, n: int) -> list[str] | None:
    found = {}
    for ln in text.splitlines():
        m = re.match(r"\s*(\d+)\s*[|:.)]\s*(.*)", ln)
        if m and 1 <= int(m.group(1)) <= n:
            found[int(m.group(1))] = m.group(2).strip()
    if len(found) != n or not all(found.values()):
        return None
    return [found[i] for i in range(1, n + 1)]


def translate_session(session: Session, backend: Backend, target: str, mode: str = "epure",
                      progress: Progress | None = None) -> Session:
    """Copie de la session dont chaque segment est traduit (le texte d'origine reste intact)."""
    target = "en" if target == "en" else "fr"
    tr = copy.copy(session)                      # copie de travail, jamais enregistrée
    tr._lock = threading.RLock()
    with session._lock:
        for k, v in vars(session).items():
            if k != "_lock" and isinstance(v, (list, dict)):
                setattr(tr, k, copy.deepcopy(v))
    tr.save = lambda *a, **k: None
    segs = [s for s in tr.segments if s.display(mode).strip()]
    sys_p = _tr_prompt(target)
    for i in range(0, len(segs), BATCH):
        batch = segs[i:i + BATCH]
        src = [s.display(mode).replace("\n", " ") for s in batch]
        if all(s.language == target for s in batch):
            out = src
        else:
            got = backend.chat(sys_p, "\n".join(f"{k + 1}| {t}" for k, t in enumerate(src)),
                               max_tokens=max(256, sum(len(t) for t in src)))
            out = _parse_numbered(got, len(batch))
            if out is None:     # le modèle a fusionné des lignes : une à la fois
                out = [s if seg.language == target else backend.chat(sys_p, f"1| {s}", max_tokens=len(s) + 128)
                       .split("|", 1)[-1].strip() for s, seg in zip(src, batch)]
        for seg, t in zip(batch, out):
            seg.text, seg.language, seg.words = t, target, []
        progress and progress(min(i + BATCH, len(segs)), len(segs))
    return tr
