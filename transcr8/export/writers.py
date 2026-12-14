"""Exports : TXT, Word (.docx), PDF, sous-titres SRT/VTT, JSON."""
from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from transcr8.export.house_style import HouseStyle
from transcr8.export import i18n
from transcr8.export.readable import Paragrapher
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
    style: str = "bandeau"            # epure | bandeau | couverture (PDF et Word)
    lang: str = "fr"                  # fr | en : langue des mentions du document
    brand: str = "captiv8"            # captiv8 | client | both (logo affiché ; client = opt.logo)
    client_color: bool = True         # avec le logo du client, l'accent prend la couleur du logo
    house: dict = field(default_factory=dict)   # style maison du client (voir house_style)


@dataclass
class Paragraph:
    speaker: str
    start: float
    end: float
    parts: list[tuple[str, bool]] = field(default_factory=list)   # (texte, incertain)
    speaker_id: str = ""
    para: Paragrapher = field(default_factory=Paragrapher)

    @property
    def blocks(self) -> list[list[tuple[str, bool]]]:
        """Paragraphes aérés (listes de phrases)."""
        return self.para.blocks

    def add(self, text: str, start: float, end: float, flagged: bool, key: str = "") -> None:
        self.parts.append((text, flagged))
        self.para.add(text, start, end, flagged, key)
        self.end = end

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
    house = HouseStyle.from_dict(opt.house)
    for item in session.timeline():
        if isinstance(item, Marker):
            if opt.markers:
                out.append(Marker(item.time, i18n.L(item.label), item.id))
                cur = None
            continue
        text = house.apply(item.display(opt.mode))
        if not text:
            continue
        sp = session.speaker(item.speaker)
        if cur is not None and cur.speaker_id == item.speaker and item.start - cur.end <= MERGE_GAP:
            cur.add(text, item.start, item.end, item.flagged, item.id)
            continue
        first = item.speaker not in seen
        seen.add(item.speaker)
        label = i18n.name(sp.label(with_role=opt.speaker_roles and first)) if sp else i18n.L("Intervenant")
        cur = Paragraph(label, item.start, item.end, speaker_id=item.speaker)
        cur.add(text, item.start, item.end, item.flagged, item.id)
        out.append(cur)
    return out


def header_lines(session: Session) -> list[str]:
    lines = [session.title or "Transcription"]
    meta = []
    if session.client:
        meta.append(f"{i18n.L('Client')} : {session.client}")
    if session.place:
        meta.append(f"{i18n.L('Lieu')} : {session.place}")
    try:
        meta.append(i18n.L("Date") + " : " + datetime.fromisoformat(session.created).strftime("%Y-%m-%d"))
    except ValueError:
        pass
    meta.append(f"{i18n.L('Durée')} : {tc(session.duration)}")
    return lines + meta


def speakers_list(session: Session) -> list[str]:
    return [sp.label(with_role=True) for sp in session.used_speakers()]


# ---------------- TXT ----------------
TXT_W = 78


def to_txt(session: Session, path: Path, opt: ExportOptions) -> Path:
    from transcr8.export.pdf_brand import _meta_line
    from transcr8.export.pdf_brand import Brand
    br = Brand(session, opt)
    bar = "═" * TXT_W
    if br.mode == "client":
        left, right = "  " + (session.client or "TRANSCRIPTION").upper(), "  "
    elif br.mode == "both":
        left, right = "  " + (session.client or "").upper() + "  ·  " + i18n.L("Transcr8 par Captiv8"), "  "
    else:
        left, right = "  TRANSCR8  ·  " + i18n.L("par Captiv8"), "captiv8.live  "
    L = [bar, left + " " * (TXT_W - len(left) - len(right)) + right, bar, ""]
    L += textwrap.wrap(session.title or "Transcription", TXT_W)
    L.append(_meta_line(session, tc).replace("&amp;", "&"))
    L.append("")
    sps = session.used_speakers()
    if sps:
        L.append(i18n.L("INTERVENANTS"))
        for sp in sps:
            extra = ", ".join(x for x in (sp.role, sp.organization) if x)
            L.append(f"  • {i18n.name(sp.name)}" + (f" — {extra}" if extra else ""))
        L.append("")
    L += ["─" * TXT_W, ""]
    for b in build(session, opt):
        if isinstance(b, Marker):
            lab = f" {b.label.upper()}" + (f" · {tc(b.time, opt.offset)}" if opt.timestamps else "") + " "
            L += ["", lab.center(TXT_W, "─"), ""]
            continue
        name, _, role = b.speaker.partition(" (")
        head = name.upper() + (f"   [{tc(b.start, opt.offset)}]" if opt.timestamps else "")
        L.append(head)
        if role:
            L.append(role.rstrip(")"))
        L.append("")
        for bl in b.blocks:
            L += textwrap.wrap(" ".join(t for t, _ in bl), TXT_W)
            L.append("")
        L.append("")
    L += ["─" * TXT_W]
    if br.mode != "client":
        L.append(i18n.L("Transcription réalisée avec Transcr8 par Captiv8 · captiv8.live"))
    path.write_text("\n".join(L).replace("\u202f", " ").replace("\u00a0", " "), "utf-8")
    return path


# ---------------- Word ----------------
def _docx_field(paragraph, instr: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        elif text == instr:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = f" {instr} "
        else:
            el = OxmlElement("w:t")
            el.text = text
        run._r.append(el)


def _docx_shade(cell, hex_color: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(sh)


def _docx_left_bar(paragraph, hex_color: str = "FF0000") -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    pPr = paragraph._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    for k, v in (("w:val", "single"), ("w:sz", "16"), ("w:space", "10"), ("w:color", hex_color)):
        left.set(qn(k), v)
    bdr.append(left)
    pPr.append(bdr)


def to_docx(session: Session, path: Path, opt: ExportOptions) -> Path:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.shared import Cm, Pt, RGBColor

    from transcr8.config import asset
    from transcr8.export.pdf_brand import _meta_line

    INK, GREY = RGBColor(0x1D, 0x1D, 0x1B), RGBColor(0x77, 0x78, 0x7B)
    d = docx.Document()
    st = d.styles["Normal"]
    st.font.name = "Helvetica"
    st.font.size = Pt(11)
    st.font.color.rgb = INK
    st.paragraph_format.line_spacing = 1.35
    sec = d.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.0)
    from transcr8.export.pdf_brand import Brand, _fit
    br = Brand(session, opt)
    ACC = br.accent.lstrip("#").upper()
    RED = RGBColor.from_string(ACC)          # accent : rouge Captiv8 ou couleur du client
    # En-tête sur chaque page : logo Captiv8 ou logo du client
    hp = sec.header.paragraphs[0]
    if opt.style == "bandeau":
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        pPr = hp._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "1D1D1B")):
            shd.set(qn(k), v)
        pPr.append(shd)
        bdr = OxmlElement("w:pBdr")
        bot = OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "24"), ("w:space", "4"), ("w:color", ACC)):
            bot.set(qn(k), v)
        bdr.append(bot)
        pPr.append(bdr)
    lw, lh = _fit(br.logo, 5.0, 1.0)          # proportions (en cm)
    hp.add_run().add_picture(br.logo, width=Cm(lw), height=Cm(lh))
    on_dark = opt.style == "bandeau"
    if on_dark:
        r = hp.add_run("   TRANSCRIPTION")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(11), RGBColor(0xFF, 0xFF, 0xFF)
    if br.name:
        r = hp.add_run("   " + br.name)
        r.bold, r.font.size = True, Pt(9)
        if on_dark:
            r.font.color.rgb = RGBColor(0xBD, 0xBD, 0xB9)
    if br.sub:
        r = hp.add_run("  " + br.sub)
        r.font.size, r.font.color.rgb = Pt(9), (RGBColor(0xBD, 0xBD, 0xB9) if on_dark else GREY)
    # Pied de page : titre · signature · page X / Y
    fp = sec.footer.paragraphs[0]
    credit = "" if br.mode == "client" else "  ·  " + i18n.L("Transcr8 par Captiv8") + "  ·  captiv8.live"
    r = fp.add_run(f"{session.title}{credit}\t\t")
    r.font.size, r.font.color.rgb = Pt(8), GREY
    _docx_field(fp, "PAGE")
    fp.add_run(" / ").font.size = Pt(8)
    _docx_field(fp, "NUMPAGES")

    t = d.add_paragraph()
    r = t.add_run(session.title or "Transcription")
    r.bold, r.font.size = True, Pt(22)
    t.paragraph_format.space_after = Pt(2)
    m = d.add_paragraph()
    r = m.add_run(_meta_line(session, tc).replace("&amp;", "&"))
    r.font.size, r.font.color.rgb = Pt(9.5), GREY
    rule = d.add_paragraph()
    r = rule.add_run("▬▬▬▬")
    r.font.color.rgb, r.font.size = RED, Pt(10)
    sps = session.used_speakers()
    if sps:
        tb = d.add_table(rows=len(sps) + 1, cols=2)
        c0 = tb.rows[0].cells[0].merge(tb.rows[0].cells[1])
        r = c0.paragraphs[0].add_run(i18n.L("INTERVENANTS"))
        r.bold, r.font.size, r.font.color.rgb = True, Pt(8), GREY
        for i, sp in enumerate(sps, 1):
            a, b = tb.rows[i].cells
            a.paragraphs[0].add_run(i18n.name(sp.name)).bold = True
            rr = b.paragraphs[0].add_run(", ".join(x for x in (sp.role, sp.organization) if x))
            rr.font.color.rgb = GREY
        for row in tb.rows:
            for cell in row.cells:
                _docx_shade(cell, "F2F2F0")
        d.add_paragraph()
    for b in build(session, opt):
        if isinstance(b, Marker):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(10)
            r = p.add_run(f"——  {b.label.upper()}" + (f"   {tc(b.time, opt.offset)}" if opt.timestamps else "") + "  ——")
            r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), RED
            continue
        # Style A « Épuré » : nom sur une ligne, texte pleine largeur en dessous
        name, _, role = b.speaker.partition(" (")
        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(name)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(10.5), RED
        if role:
            r = p.add_run("   " + role.rstrip(")"))
            r.font.size, r.font.color.rgb = Pt(9), GREY
        if opt.timestamps:
            r = p.add_run("   · " + tc(b.start, opt.offset))
            r.font.size, r.font.color.rgb = Pt(9), GREY
        for bl in b.blocks:
            body = d.add_paragraph()
            body.paragraph_format.space_after = Pt(8)
            if opt.style != "epure":          # Bandeau / Couverture : filet rouge à gauche du texte
                body.paragraph_format.left_indent = Cm(0.45)
                _docx_left_bar(body, ACC)
            for i, (txt, unc) in enumerate(bl):
                run = body.add_run(("" if i == 0 else " ") + txt)
                if unc and opt.highlight_uncertain:
                    run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    d.core_properties.author = br.author
    d.core_properties.title = session.title
    d.save(str(path))
    return path


# ---------------- PDF ----------------
def to_pdf(session: Session, path: Path, opt: ExportOptions) -> Path:
    from transcr8.export.pdf_brand import render_pdf
    return render_pdf(session, path, opt, build(session, opt), tc, opt.style)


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
    i18n.set_lang(opt.lang)
    try:
        return fn(session, Path(path).with_suffix("." + ext), opt)
    finally:
        i18n.set_lang("fr")   # l'affichage à l'écran reste en français
