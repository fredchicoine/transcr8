"""Fenêtre de sortie des sous-titres (2e écran → switcher, projecteur, OBS par capture d'écran).

Fond uni pour la découpe : noir (luma key), blanc, vert ou bleu (chroma key), ou toute couleur.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

BACKGROUNDS = [  # (libellé, couleur, couleur du texte par défaut)
    ("Noir — luma key", "#000000", "#ffffff"),
    ("Blanc — luma key inversé", "#ffffff", "#000000"),
    ("Vert — chroma key", "#00b140", "#ffffff"),
    ("Bleu — chroma key", "#0047bb", "#ffffff"),
]


@dataclass
class Run:
    text: str
    is_name: bool = False
    old: bool = False
    newline: bool = False   # commence une nouvelle ligne (changement d'intervenant)


def items_to_runs(items: list[dict], names: bool, upper: bool = False) -> list[Run]:
    """Mots à afficher ; un changement d'intervenant commence une nouvelle ligne."""
    runs: list[Run] = []
    for i, it in enumerate(items):
        old = i < len(items) - 1
        item_runs: list[Run] = []
        if names and it.get("new_speaker") and it.get("speaker"):
            item_runs.append(Run((it["speaker"].upper() if upper else it["speaker"]) + " :", True, old))
        item_runs += [Run(w.upper() if upper else w, False, old) for w in it["text"].split()]
        if item_runs and it.get("new_speaker") and runs:
            item_runs[0].newline = True
        runs += item_runs
    return runs


def wrap(runs: list[Run], width: float, measure) -> list[list[Run]]:
    """Coupe en lignes ; `measure(text, is_name)` donne la largeur en pixels."""
    lines: list[list[Run]] = [[]]
    x = 0.0
    space = measure(" ", False)
    for r in runs:
        w = measure(r.text, r.is_name)
        if r.newline and lines[-1]:
            lines.append([])
            x = 0.0
        if lines[-1] and x + space + w > width:
            lines.append([])
            x = 0.0
        if lines[-1]:
            x += space
        lines[-1].append(r)
        x += w
    return [ln for ln in lines if ln]


class CaptionWindow(QWidget):
    def __init__(self, cfg: dict, source, parent=None):
        """`source(n)` renvoie les derniers passages (voir MainWindow.captions)."""
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Transcr8 — sortie sous-titres")
        self.setCursor(Qt.BlankCursor)
        self.cfg = dict(cfg)
        self.source = source
        self.items: list[dict] = []
        self._timer = QTimer(self, interval=250, timeout=self.refresh)
        self._timer.start()

    def configure(self, cfg: dict) -> None:
        self.cfg.update(cfg)
        self.update()

    def refresh(self) -> None:
        items = self.source(10) or []
        if items != self.items:
            self.items = items
            self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:   # Échap ferme la sortie
            self.close()

    def _fonts(self):
        size = float(self.cfg.get("size", 60)) * self.height() / 1080.0   # taille relative à du 1080
        f = QFont(self.cfg.get("font") or "Helvetica Neue")
        f.setPixelSize(max(8, int(size)))
        f.setWeight(QFont.DemiBold)
        fn = QFont(f)
        fn.setWeight(QFont.Black)
        return f, fn

    def paintEvent(self, _):
        c = self.cfg
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(c.get("bg", "#000000")))
        if not self.items:
            return
        f, fn = self._fonts()
        fm, fmn = QFontMetricsF(f), QFontMetricsF(fn)
        mx = self.width() * float(c.get("margin", 6)) / 100.0
        my = self.height() * float(c.get("margin", 6)) / 100.0
        width = self.width() - 2 * mx
        runs = items_to_runs(self.items, bool(c.get("names", True)), bool(c.get("upper", False)))
        lines = wrap(runs, width, lambda t, n: (fmn if n else fm).horizontalAdvance(t))
        lines = lines[-int(c.get("lines", 2)):]
        lh = fm.height() * 1.18
        block = lh * len(lines)
        pos = c.get("position", "bottom")
        y0 = (self.height() - my - block) if pos == "bottom" else my if pos == "top" else (self.height() - block) / 2
        fg = QColor(c.get("fg", "#ffffff"))
        name_c = QColor(c.get("name_color", "#ffcc00"))
        space = fm.horizontalAdvance(" ")
        outline = bool(c.get("outline", False))
        for i, ln in enumerate(lines):
            lw = sum((fmn if r.is_name else fm).horizontalAdvance(r.text) for r in ln) + space * (len(ln) - 1)
            x = mx + (width - lw) / 2 if c.get("align") == "center" else mx
            y = y0 + i * lh + fm.ascent()
            for r in ln:
                font = fn if r.is_name else f
                col = QColor(name_c if r.is_name else fg)
                if r.old and c.get("dim_old", False):
                    col.setAlphaF(0.75)
                if outline:
                    path = QPainterPath()
                    path.addText(x, y, font, r.text)
                    w = max(2.0, QFontMetricsF(font).height() / 10)
                    p.strokePath(path, QPen(QColor("#000000"), w * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.fillPath(path, col)
                else:
                    p.setFont(font)
                    p.setPen(col)
                    p.drawText(QRectF(x, y - fm.ascent(), self.width(), lh), Qt.AlignLeft | Qt.AlignTop, r.text)
                x += (fmn if r.is_name else fm).horizontalAdvance(r.text) + space
