"""Rendu PDF aux couleurs de Captiv8 — trois styles au choix.

- « epure »     : en-tête discret, noms dans une colonne à gauche, texte aéré à droite.
- « bandeau »   : bandeau noir Captiv8 en haut de chaque page, une seule colonne.
- « couverture »: page couverture noire, puis pages intérieures sobres.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (CondPageBreak, Flowable, Image, KeepTogether, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph as P, Spacer, Table, TableStyle)
from reportlab.platypus.doctemplate import BaseDocTemplate
from reportlab.platypus.frames import Frame

from transcr8.export import i18n
from transcr8.config import asset
from transcr8.session import Marker, Session

RED = colors.HexColor("#ff0000")
INK = colors.HexColor("#1d1d1b")
GREY = colors.HexColor("#77787b")
LIGHT = colors.HexColor("#f2f2f0")
RULE = colors.HexColor("#d9d9d6")
W, H = LETTER
M = 2.2 * cm

STYLES = {"epure": "Épuré", "bandeau": "Bandeau", "couverture": "Couverture"}


def _s(name, **kw) -> ParagraphStyle:
    base = dict(fontName="Helvetica", fontSize=11, leading=16.5, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


BODY = _s("body", spaceAfter=9)
NAME = _s("name", fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=RED)
NAME_INK = _s("name_ink", fontName="Helvetica-Bold", fontSize=11.5, leading=14)
ROLE = _s("role", fontSize=8.5, leading=11, textColor=GREY)
TIME = _s("time", fontSize=8.5, leading=11, textColor=GREY)
TITLE = _s("title", fontName="Helvetica-Bold", fontSize=22, leading=27)
META = _s("meta", fontSize=9.5, leading=13, textColor=GREY)
SMALLCAP = _s("sc", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=GREY)
LIST = _s("list", fontSize=10, leading=14)


def safe(t: str) -> str:
    return escape(t.replace("\u202f", "\u00a0").replace(" :", "\u00a0:"))


class NumberedCanvas(rl_canvas.Canvas):
    """Permet « Page 3 / 12 »."""

    def __init__(self, *a, skip_first: bool = False, **k):
        super().__init__(*a, **k)
        self._pages = []
        self.skip_first = skip_first

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._pages)
        for st in self._pages:
            self.__dict__.update(st)
            self.total_pages = n
            self._draw_after()
            super().showPage()
        super().save()

    def _draw_after(self):
        if self.skip_first and self._pageNumber == 1:
            return
        self.setFont("Helvetica", 7.5)
        self.setFillColor(GREY)
        self.drawRightString(W - M, 0.98 * cm, f"{self._pageNumber} / {self.total_pages}")


class MarkerFlow(Flowable):
    """Marqueur : ligne fine — TEXTE — ligne fine."""

    def __init__(self, label: str, when: str, width: float):
        super().__init__()
        self.label, self.when, self.w = label, when, width

    def wrap(self, aw, ah):
        return aw, 28

    def draw(self):
        c = self.canv
        txt = f"{self.label.upper()}   {self.when}".strip()
        c.setFont("Helvetica-Bold", 8)
        tw = c.stringWidth(txt, "Helvetica-Bold", 8)
        mid = self.width_avail / 2 if hasattr(self, "width_avail") else W / 2 - M
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.line(0, 12, mid - tw / 2 - 10, 12)
        c.line(mid + tw / 2 + 10, 12, 2 * mid, 12)
        c.setFillColor(RED)
        c.drawCentredString(mid, 9, txt)

    def wrapOn(self, canv, aw, ah):
        self.width_avail = aw
        return super().wrapOn(canv, aw, ah)


def _sentences_html(block, highlight: bool) -> str:
    out = []
    for t, unc in block:
        out.append(f'<span backColor="#fff3a0">{safe(t)}</span>' if unc and highlight else safe(t))
    return " ".join(out)


def _meta_line(session: Session, tc) -> str:
    from datetime import datetime
    bits = []
    if session.client:
        bits.append(session.client)
    if session.place:
        bits.append(session.place)
    try:
        bits.append(datetime.fromisoformat(session.created).strftime("%Y-%m-%d"))
    except ValueError:
        pass
    bits.append(i18n.L("Durée") + " " + tc(session.duration))
    return "  ·  ".join(safe(b) for b in bits)


def _speakers_box(session: Session, width: float):
    sps = session.used_speakers()
    if not sps:
        return []
    rows = [[P(i18n.L("INTERVENANTS"), SMALLCAP), ""]]
    for sp in sps:
        extra = ", ".join(x for x in (sp.role, sp.organization) if x)
        rows.append([P(f"<b>{safe(i18n.name(sp.name))}</b>", LIST), P(safe(extra), _s("x", fontSize=9.5, leading=14,
                                                                          textColor=GREY))])
    t = Table(rows, colWidths=[width * 0.42, width * 0.58])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("SPAN", (0, 0), (-1, 0)),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, -1), (-1, -1), 9),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBEFORE", (0, 0), (0, -1), 3, RED)]))
    return [t, Spacer(1, 18)]


# ---------------------------------------------------------------- corps
def _turns_two_columns(items, opt, tc, width) -> list:
    """Style épuré : nom à gauche, paragraphes à droite."""
    left = 4.0 * cm
    flows = []
    for b in items:
        if isinstance(b, Marker):
            flows.append(MarkerFlow(b.label, tc(b.time, opt.offset) if opt.timestamps else "", width))
            continue
        name, _, role = b.speaker.partition(" (")
        head = [P(safe(name), NAME)]
        if role:
            head.append(P(safe(role.rstrip(")")), ROLE))
        if opt.timestamps:
            head.append(P(tc(b.start, opt.offset), TIME))
        paras = [P(_sentences_html(bl, opt.highlight_uncertain), BODY) for bl in b.blocks]
        t = Table([[head, paras]], colWidths=[left, width - left])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (0, 0), 12), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        t.splitByRow = True
        flows += [CondPageBreak(3 * cm), t, Spacer(1, 8)]
    return flows


def _turns_above(items, opt, tc, width) -> list:
    """Style épuré : nom en rouge sur une ligne, texte pleine largeur en dessous."""
    flows = []
    for b in items:
        if isinstance(b, Marker):
            flows.append(MarkerFlow(b.label, tc(b.time, opt.offset) if opt.timestamps else "", width))
            continue
        name, _, role = b.speaker.partition(" (")
        line = safe(name)
        if role:
            line += f'  <font name="Helvetica" size="9" color="#77787b">{safe(role.rstrip(")"))}</font>'
        if opt.timestamps:
            line += f'  <font name="Helvetica" size="8.5" color="#77787b">· {tc(b.start, opt.offset)}</font>'
        paras = [P(_sentences_html(bl, opt.highlight_uncertain), BODY) for bl in b.blocks]
        first = paras[:1]
        flows += [CondPageBreak(2.5 * cm), KeepTogether([P(line, NAME), Spacer(1, 3)] + first)]
        flows += paras[1:] + [Spacer(1, 8)]
    return flows


def _turns_single(items, opt, tc, width, name_style) -> list:
    """Bandeau / couverture : nom au-dessus, paragraphes en dessous avec un filet rouge."""
    flows = []
    for b in items:
        if isinstance(b, Marker):
            flows.append(MarkerFlow(b.label, tc(b.time, opt.offset) if opt.timestamps else "", width))
            continue
        name, _, role = b.speaker.partition(" (")
        line = f"{safe(name)}"
        if role:
            line += f'  <font name="Helvetica" size="9" color="#77787b">{safe(role.rstrip(")"))}</font>'
        if opt.timestamps:
            line += f'  <font name="Helvetica" size="8.5" color="#77787b">· {tc(b.start, opt.offset)}</font>'
        head = P(line, name_style)
        paras = [P(_sentences_html(bl, opt.highlight_uncertain), BODY) for bl in b.blocks]
        body = Table([[paras]], colWidths=[width - 0.45 * cm])
        body.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, -1), 2, RED), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                                  ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        body.splitByRow = True
        flows += [CondPageBreak(3 * cm), KeepTogether([head, Spacer(1, 4)]), body, Spacer(1, 14)]
    return flows


# ---------------------------------------------------------------- couleur d'accent
CAPTIV8_RED = "#ff0000"


def accent_from_logo(path: str) -> str:
    """Couleur dominante d'un logo (ignore blanc, noir, gris et transparence),
    assombrie au besoin pour rester lisible sur fond blanc. Repli : rouge Captiv8."""
    try:
        import colorsys

        from PIL import Image
        im = Image.open(path).convert("RGBA")
        im.thumbnail((160, 160))
        counts: dict = {}
        import numpy as np
        for r, g, b, a in np.asarray(im).reshape(-1, 4).tolist():
            if a < 128:
                continue
            h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            if s < 0.25 or l < 0.12 or l > 0.9:      # blanc, noir, gris
                continue
            key = (r // 16, g // 16, b // 16)
            counts[key] = counts.get(key, 0) + 1
        if not counts:
            return CAPTIV8_RED
        r, g, b = (v * 16 + 8 for v in max(counts, key=counts.get))
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        l = min(l, 0.45)                              # contraste sur blanc
        r, g, b = (round(v * 255) for v in colorsys.hls_to_rgb(h, l, s))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return CAPTIV8_RED


def _set_accent(hex_color: str) -> None:
    """Toutes les références à RED (styles, filets, marqueurs) suivent la couleur choisie."""
    c = colors.HexColor(hex_color)
    RED.red, RED.green, RED.blue = c.red, c.green, c.blue


# ---------------------------------------------------------------- marque (Captiv8 ou client)
class Brand:
    """Quel logo et quelle signature afficher.
    mode « captiv8 » : logo et signature Captiv8 (défaut)
    mode « client »  : logo du client à la place de Captiv8, aucune mention de Captiv8
    mode « both »    : logo du client en vedette, petit logo et signature Captiv8 en pied de page"""

    def __init__(self, session: Session, opt=None):
        client_logo = getattr(opt, "logo", "") or ""
        mode = getattr(opt, "brand", "captiv8")
        has_client = bool(client_logo) and Path(client_logo).exists()
        if not has_client:
            mode = "captiv8"
        self.mode = mode
        c8 = str(asset("captiv8_256.png"))
        self.logo = client_logo if mode in ("client", "both") else c8
        self.footer_logo = None if mode == "client" else c8
        if mode == "captiv8":
            self.name, self.sub = "Transcr8", i18n.L("par Captiv8")
            self.credit_bold, self.credit = "Transcr8", i18n.L("par Captiv8") + "  ·  captiv8.live"
        elif mode == "both":
            self.name, self.sub = session.client or "", ""
            self.credit_bold, self.credit = "Transcr8", i18n.L("par Captiv8") + "  ·  captiv8.live"
        else:
            self.name, self.sub = session.client or "", ""
            self.credit_bold, self.credit = session.client or "", ""
        self.author = session.client if mode == "client" and session.client else "Captiv8"
        follow = getattr(opt, "client_color", True)
        self.accent = accent_from_logo(client_logo) if mode != "captiv8" and follow else CAPTIV8_RED


_BRAND: Brand | None = None


def _fit(path: str, bw: float, bh: float) -> tuple[float, float]:
    from reportlab.lib.utils import ImageReader
    iw, ih = ImageReader(path).getSize()
    s = min(bw / iw, bh / ih)
    return iw * s, ih * s


def _draw_fit(c, path, x, y, bw, bh, align="left", badge=False) -> float:
    """Dessine un logo dans une boîte en gardant ses proportions ; retourne la largeur utilisée."""
    w, h = _fit(path, bw, bh)
    if align == "right":
        x = x - w
    y = y + (bh - h) / 2
    if badge:
        c.setFillColor(colors.white)
        c.roundRect(x - 3, y - 3, w + 6, h + 6, 5, stroke=0, fill=1)
    c.drawImage(path, x, y, w, h, mask="auto")
    return w


# ---------------------------------------------------------------- décor des pages
def _logo(c, x, y, size, badge=False, align="left", path=None) -> float:
    p = path or (_BRAND.logo if _BRAND else str(asset("captiv8_256.png")))
    return _draw_fit(c, p, x, y, size * 3.5, size, align, badge)


def _footer(c, session, dark_rule=False):
    c.setStrokeColor(RED if dark_rule else RULE)
    c.setLineWidth(0.8 if dark_rule else 0.5)
    c.line(M, 1.55 * cm, W - M, 1.55 * cm)
    b = _BRAND
    x = M
    if b.footer_logo:
        x += _draw_fit(c, b.footer_logo, M, 0.75 * cm, 0.55 * cm, 0.55 * cm) + 0.2 * cm
    c.setFont("Helvetica-Bold", 7.5)
    c.setFillColor(INK)
    c.drawString(x, 0.98 * cm, b.credit_bold)
    c.setFont("Helvetica", 7.5)
    c.setFillColor(GREY)
    c.drawString(x + c.stringWidth(b.credit_bold + " ", "Helvetica-Bold", 7.5), 0.98 * cm, b.credit)


def _page_epure(c, session, first: bool):
    if not first:
        c.setFont("Helvetica", 8)
        c.setFillColor(GREY)
        c.drawString(M, H - 1.3 * cm, (session.title or "Transcription")[:90])
        _logo(c, W - M, H - 1.5 * cm, 0.6 * cm, align="right")
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.line(M, H - 1.7 * cm, W - M, H - 1.7 * cm)
    _footer(c, session)


def _page_bandeau(c, session, first: bool):
    bh = 2.0 * cm if first else 1.3 * cm
    c.setFillColor(INK)
    c.rect(0, H - bh, W, bh, stroke=0, fill=1)
    c.setFillColor(RED)
    c.rect(0, H - bh - 0.12 * cm, W, 0.12 * cm, stroke=0, fill=1)
    ls = 1.15 * cm if first else 0.7 * cm
    lw = _logo(c, M, H - bh / 2 - ls / 2, ls, badge=True)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 15 if first else 10)
    c.drawString(M + lw + 0.45 * cm, H - bh / 2 - (5 if first else 3.5), "TRANSCRIPTION")
    c.setFont("Helvetica", 9 if first else 8)
    c.setFillColor(colors.HexColor("#bdbdb9"))
    right = ("Transcr8 · Captiv8" if _BRAND.mode != "client" else (session.client or "")) if first \
        else (session.title or "")[:70]
    c.drawRightString(W - M, H - bh / 2 - 3, right)
    _footer(c, session, dark_rule=True)


def _page_cover(c, session):
    from datetime import datetime
    c.setFillColor(INK)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(colors.white)
    if _BRAND.mode == "captiv8":
        c.circle(W / 2, H - 7.2 * cm, 2.6 * cm, stroke=0, fill=1)
        c.drawImage(_BRAND.logo, W / 2 - 2.15 * cm, H - 9.35 * cm, 4.3 * cm, 4.3 * cm, mask="auto")
    else:   # logo client : carte blanche arrondie, proportions respectées
        w, h = _fit(_BRAND.logo, 9 * cm, 4.2 * cm)
        c.roundRect(W / 2 - w / 2 - 0.6 * cm, H - 7.2 * cm - h / 2 - 0.6 * cm, w + 1.2 * cm, h + 1.2 * cm,
                    10, stroke=0, fill=1)
        c.drawImage(_BRAND.logo, W / 2 - w / 2, H - 7.2 * cm - h / 2, w, h, mask="auto")
    c.setFillColor(RED)
    c.rect(W / 2 - 1.2 * cm, H - 10.6 * cm, 2.4 * cm, 0.12 * cm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#bdbdb9"))
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(W / 2, H - 11.5 * cm, "T R A N S C R I P T I O N")


def _cover_flows(session, tc, width):
    from datetime import datetime
    w = _s("cw", fontName="Helvetica-Bold", fontSize=26, leading=31, textColor=colors.white, alignment=TA_CENTER)
    g = _s("cg", fontSize=11, leading=17, textColor=colors.HexColor("#bdbdb9"), alignment=TA_CENTER)
    n = _s("cn", fontSize=10.5, leading=16, textColor=colors.white, alignment=TA_CENTER)
    fl = [Spacer(1, 12.3 * cm), P(safe(session.title or "Transcription"), w), Spacer(1, 10)]
    fl.append(P(_meta_line(session, tc), g))
    sps = session.used_speakers()
    if sps:
        fl += [Spacer(1, 26), P(f'<font color="{_BRAND.accent}"><b>{i18n.L("INTERVENANTS")}</b></font>', _s("ch", fontSize=8,
                                                                                    alignment=TA_CENTER))]
        fl.append(Spacer(1, 6))
        for sp in sps:
            extra = ", ".join(x for x in (sp.role, sp.organization) if x)
            fl.append(P(f"<b>{safe(i18n.name(sp.name))}</b>" + (f'  <font color="#9a9a96">{safe(extra)}</font>' if extra else ""), n))
    return fl


def render_pdf(session: Session, path: Path, opt, items, tc, style: str = "epure") -> Path:
    global _BRAND
    _BRAND = Brand(session, opt)
    _set_accent(_BRAND.accent)
    width = W - 2 * M
    first_top = {"epure": 1.6 * cm, "bandeau": 3.0 * cm, "couverture": 2.2 * cm}[style]
    later_top = {"epure": 2.3 * cm, "bandeau": 2.3 * cm, "couverture": 2.2 * cm}[style]

    def deco(first):
        def f(c, d):
            c.saveState()
            if style == "epure":
                _page_epure(c, session, first)
            elif style == "bandeau":
                _page_bandeau(c, session, first)
            else:
                _page_epure(c, session, False)
            c.restoreState()
        return f

    def cover(c, d):
        c.saveState()
        _page_cover(c, session)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#9a9a96"))
        if _BRAND.mode != "client":
            c.drawCentredString(W / 2, 1.3 * cm, i18n.L("Transcr8 par Captiv8") + "  ·  captiv8.live")
        c.restoreState()

    doc = BaseDocTemplate(str(path), pagesize=LETTER, title=session.title, author=_BRAND.author,
                          creator="Transcr8")
    f_first = Frame(M, 2.0 * cm, width, H - first_top - 2.0 * cm, id="first", leftPadding=0, rightPadding=0)
    f_later = Frame(M, 2.0 * cm, width, H - later_top - 2.0 * cm, id="later", leftPadding=0, rightPadding=0)
    f_cover = Frame(M, 2.0 * cm, width, H - 2.0 * cm, id="cover", leftPadding=0, rightPadding=0)
    if style == "couverture":
        doc.addPageTemplates([PageTemplate("cover", [f_cover], onPage=cover),
                              PageTemplate("later", [f_later], onPage=deco(False))])
    else:
        doc.addPageTemplates([PageTemplate("first", [f_first], onPage=deco(True)),
                              PageTemplate("later", [f_later], onPage=deco(False))])

    story: list = []
    if style == "couverture":
        story += _cover_flows(session, tc, width)
        story += [NextPageTemplate("later"), PageBreak()]
    else:
        story.append(NextPageTemplate("later"))
        if style == "epure":
            lw, lh = _fit(_BRAND.logo, 5.5 * cm, 1.5 * cm)
            txt = []
            if _BRAND.name:
                txt.append(P(safe(_BRAND.name), _s("b", fontName="Helvetica-Bold", fontSize=13, leading=15)))
            if _BRAND.sub:
                txt.append(P(_BRAND.sub, META))
            head = Table([[Image(_BRAND.logo, lw, lh), txt]],
                         colWidths=[lw + 0.4 * cm, width - lw - 0.4 * cm])
            head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            story += [head, Spacer(1, 14)]
        story += [P(safe(session.title or "Transcription"), TITLE), Spacer(1, 4), P(_meta_line(session, tc), META)]
        if style == "epure":
            story += [Spacer(1, 10), Table([[""]], colWidths=[2.2 * cm], rowHeights=[2.5],
                                           style=[("BACKGROUND", (0, 0), (-1, -1), RED)], hAlign="LEFT")]
        story.append(Spacer(1, 16))
    story += _speakers_box(session, width) if style != "couverture" else []
    if style == "epure":
        story += _turns_above(items, opt, tc, width)
    else:
        story += _turns_single(items, opt, tc, width, NAME_INK if style == "couverture" else NAME)
    doc.build(story, canvasmaker=lambda *a, **k: NumberedCanvas(*a, skip_first=style == "couverture", **k))
    return path
