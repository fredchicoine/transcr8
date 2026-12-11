"""Exports : TXT, Word (.docx), PDF, sous-titres SRT/VTT, JSON."""
from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from transcr8.session import Marker, Segment, Session

MERGE_GAP = 3.0


@dataclass
class ExportOptions:
    mode: str = "epure"               # verbatim | epure
    timestamps: bool = True
    offset: float = 0.0               # décalage de timecode (synchro vidéo)
    markers: bool = True
    highlight_uncertain: bool = False
    logo: str = ""
    speaker_roles: bool = True        # fonction à la première prise de parole


@dataclass
class Paragraph:
    speaker: str
    start: float
    end: float
    parts: list[tuple[str, bool]] = field(default_factory=list)   # (texte, incertain)
    speaker_id: str = ""

    @property
    def text(self) -> str:
        return " ".join(t for t, _ in self.parts if t)


def tc(seconds: float, offset: float = 0.0, ms: bool = False, sep: str = ",") -> str:
    s = max(0.0, seconds + offset)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if ms:
        return f"{int(h):02d}:{int(m):02d}:{int(sec):02d}{sep}{int(round((sec % 1) * 1000)) % 1000:03d}"
    return f"{int(h):02d}:{int(m):02d}:{int(sec):02d}"


def build(session: Session, opt: ExportOptions) -> list[Paragraph | Marker]:
    out: list[Paragraph | Marker] = []
    seen: set[str] = set()
    cur: Paragraph | None = None
    for item in session.timeline():
        if isinstance(item, Marker):
            if opt.markers:
                out.append(item)
                cur = None
            continue
        text = item.display(opt.mode)
        if not text:
            continue
        sp = session.speaker(item.speaker)
        if cur is not None and cur.speaker_id == item.speaker and item.start - cur.end <= MERGE_GAP:
            cur.parts.append((text, item.flagged))
            cur.end = item.end
            continue
        first = item.speaker not in seen
        seen.add(item.speaker)
        label = sp.label(with_role=opt.speaker_roles and first) if sp else "Intervenant"
        cur = Paragraph(label, item.start, item.end, [(text, item.flagged)], item.speaker)
        out.append(cur)
    return out


def header_lines(session: Session) -> list[str]:
    lines = [session.title or "Transcription"]
    meta = []
    if session.client:
        meta.append(f"Client : {session.client}")
    if session.place:
        meta.append(f"Lieu : {session.place}")
    try:
        meta.append("Date : " + datetime.fromisoformat(session.created).strftime("%Y-%m-%d"))
    except ValueError:
        pass
    meta.append(f"Durée : {tc(session.duration)}")
    return lines + meta


def speakers_list(session: Session) -> list[str]:
    return [sp.label(with_role=True) for sp in session.used_speakers()]


# ---------------- TXT ----------------
def to_txt(session: Session, path: Path, opt: ExportOptions) -> Path:
    lines = header_lines(session)
    lines.append("")
    sps = speakers_list(session)
    if sps:
        lines.append("Intervenants :")
        lines += [f"  - {s}" for s in sps]
        lines.append("")
    lines.append("—" * 40)
    lines.append("")
    for b in build(session, opt):
        if isinstance(b, Marker):
            lines.append(f"[{tc(b.time, opt.offset)}] ——— {b.label} ———" if opt.timestamps else f"——— {b.label} ———")
        else:
            prefix = f"[{tc(b.start, opt.offset)}] " if opt.timestamps else ""
            lines.append(f"{prefix}{b.speaker} :")
            lines.append(textwrap.fill(b.text, 100))
        lines.append("")
    lines.append("—" * 40)
    lines.append("Transcription : Transcr8 par Captiv8")
    path.write_text("\n".join(lines), "utf-8")
    return path


# ---------------- Word ----------------
def to_docx(session: Session, path: Path, opt: ExportOptions) -> Path:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.shared import Cm, Pt, RGBColor

    d = docx.Document()
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)
    for sec in d.sections:
        sec.left_margin = sec.right_margin = Cm(2.2)
    if opt.logo and Path(opt.logo).exists():
        d.add_picture(opt.logo, width=Cm(4))
    head = header_lines(session)
    d.add_heading(head[0], level=0)
    for line in head[1:]:
        p = d.add_paragraph(line)
        p.paragraph_format.space_after = Pt(0)
    sps = speakers_list(session)
    if sps:
        d.add_heading("Intervenants", level=2)
        for s in sps:
            d.add_paragraph(s, style="List Bullet")
    d.add_heading("Transcription", level=1)
    for b in build(session, opt):
        if isinstance(b, Marker):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(f"— {b.label} —" + (f"  [{tc(b.time, opt.offset)}]" if opt.timestamps else ""))
            r.italic = True
            r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            continue
        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(b.speaker)
        r.bold = True
        if opt.timestamps:
            r2 = p.add_run(f"   {tc(b.start, opt.offset)}")
            r2.font.size = Pt(9)
            r2.font.color.rgb = RGBColor(0x88, 0x88, 0x88)
        body = d.add_paragraph()
        body.paragraph_format.space_after = Pt(4)
        for i, (t, unc) in enumerate(b.parts):
            run = body.add_run(("" if i == 0 else " ") + t)
            if unc and opt.highlight_uncertain:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    sec = d.sections[0]
    sec.footer.paragraphs[0].text = f"{session.title} — Transcription : Transcr8 par Captiv8"
    d.save(str(path))
    return path


# ---------------- PDF ----------------
def to_pdf(session: Session, path: Path, opt: ExportOptions) -> Path:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph as P, SimpleDocTemplate, Spacer

    def safe(t: str) -> str:
        return escape(t.replace(" ", " "))

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10.5, leading=14.5)
    spk = ParagraphStyle("s", parent=body, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=1)
    mark = ParagraphStyle("m", parent=body, alignment=1, textColor=colors.grey, fontName="Helvetica-Oblique",
                          spaceBefore=8, spaceAfter=8)
    story = []
    if opt.logo and Path(opt.logo).exists():
        story.append(Image(opt.logo, width=4 * cm, height=2 * cm, kind="proportional"))
    head = header_lines(session)
    story.append(P(safe(head[0]), ss["Title"]))
    for line in head[1:]:
        story.append(P(safe(line), body))
    sps = speakers_list(session)
    if sps:
        story.append(Spacer(1, 8))
        story.append(P("Intervenants", ss["Heading3"]))
        for s in sps:
            story.append(P("• " + safe(s), body))
    story.append(Spacer(1, 10))
    for b in build(session, opt):
        if isinstance(b, Marker):
            story.append(P(f"— {safe(b.label)} —" + (f"  [{tc(b.time, opt.offset)}]" if opt.timestamps else ""), mark))
            continue
        t = f'  <font size="8" color="#888888">{tc(b.start, opt.offset)}</font>' if opt.timestamps else ""
        story.append(P(safe(b.speaker) + t, spk))
        txt = " ".join(f'<span backColor="#fff3a0">{safe(x)}</span>' if (u and opt.highlight_uncertain) else safe(x)
                       for x, u in b.parts)
        story.append(P(txt, body))

    def footer(c, d):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.grey)
        c.drawString(2 * cm, 1.2 * cm, (session.title or "")[:70] + " — Transcr8 par Captiv8")
        c.drawRightString(LETTER[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
        c.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=LETTER, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title=session.title,
                            author="Captiv8", creator="Transcr8 par Captiv8")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path


# ---------------- Sous-titres ----------------
def _cues(session: Session, opt: ExportOptions, max_chars: int = 84, max_dur: float = 7.0):
    for s in sorted(session.segments, key=lambda x: x.start):
        text = s.display(opt.mode).replace(" ", " ").replace(" ", " ")
        if not text:
            continue
        if len(text) <= max_chars and s.end - s.start <= max_dur or not s.words:
            yield s.start, s.end, text
            continue
        # découpe sur les mots horodatés
        chunk, c_start = [], s.words[0].start
        for w in s.words:
            chunk.append(w)
            line = "".join(x.text for x in chunk).strip()
            if len(line) >= max_chars - 10 or w.end - c_start >= max_dur:
                yield c_start, w.end, line
                chunk, c_start = [], w.end
        if chunk:
            yield c_start, chunk[-1].end, "".join(x.text for x in chunk).strip()


def _wrap2(text: str) -> str:
    return "\n".join(textwrap.wrap(text, 42)[:3])


def to_srt(session: Session, path: Path, opt: ExportOptions) -> Path:
    out = []
    for i, (a, b, t) in enumerate(_cues(session, opt), 1):
        out.append(f"{i}\n{tc(a, opt.offset, True)} --> {tc(b, opt.offset, True)}\n{_wrap2(t)}\n")
    path.write_text("\n".join(out), "utf-8")
    return path


def to_vtt(session: Session, path: Path, opt: ExportOptions) -> Path:
    out = ["WEBVTT", ""]
    for a, b, t in _cues(session, opt):
        out.append(f"{tc(a, opt.offset, True, '.')} --> {tc(b, opt.offset, True, '.')}\n{_wrap2(t)}\n")
    path.write_text("\n".join(out), "utf-8")
    return path


def to_json(session: Session, path: Path, opt: ExportOptions) -> Path:
    path.write_text(json.dumps(session.to_dict(), ensure_ascii=False, indent=1), "utf-8")
    return path


EXPORTERS = {
    "Word (.docx)": ("docx", to_docx),
    "PDF": ("pdf", to_pdf),
    "Texte (.txt)": ("txt", to_txt),
    "Sous-titres SRT": ("srt", to_srt),
    "Sous-titres VTT": ("vtt", to_vtt),
    "Données JSON": ("json", to_json),
}


def export(session: Session, kind: str, path: Path, opt: ExportOptions) -> Path:
    ext, fn = EXPORTERS[kind]
    return fn(session, Path(path).with_suffix("." + ext), opt)
