from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

ACCENT = "#ff0000"      # rouge Captiv8
BG = "#141413"
PANEL = "#1d1d1b"       # noir Captiv8
TEXT = "#e8eaed"
MUTED = "#8a919e"


class VuMeter(QWidget):
    """Vu-mètre horizontal en dBFS : barre RMS + indicateur de crête maintenue."""

    def __init__(self, label: str = "", parent=None):
        super().__init__(parent)
        self.label = label
        self.rms = -120.0
        self.peak = -120.0
        self.hold = -120.0
        self._hold_ticks = 0
        self.setMinimumHeight(22)
        self.floor = -60.0

    def set_levels(self, rms: float, peak: float) -> None:
        self.rms = max(rms, self.rms - 1.5)   # retombée douce
        self.peak = peak
        if peak >= self.hold:
            self.hold, self._hold_ticks = peak, 30
        elif self._hold_ticks > 0:
            self._hold_ticks -= 1
        else:
            self.hold = max(peak, self.hold - 0.8)
        self.update()

    def _x(self, db: float, w: float) -> float:
        return max(0.0, min(1.0, (db - self.floor) / -self.floor)) * w

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0d0f12"))
        p.drawRoundedRect(r, 4, 4)
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0.0, QColor("#2ecc71"))
        g.setColorAt(self._x(-18, 1), QColor("#2ecc71"))
        g.setColorAt(self._x(-9, 1), QColor("#f1c40f"))
        g.setColorAt(self._x(-3, 1), QColor("#e74c3c"))
        g.setColorAt(1.0, QColor("#e74c3c"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(r.left(), r.top(), self._x(self.rms, r.width()), r.height()), 4, 4)
        px = r.left() + self._x(self.hold, r.width())
        p.setBrush(QColor("#ffffff"))
        p.drawRect(QRectF(px - 1.5, r.top() + 2, 3, r.height() - 4))
        p.setPen(QColor(255, 255, 255, 40))
        for db in (-48, -36, -24, -18, -12, -6, -3):
            x = r.left() + self._x(db, r.width())
            p.drawLine(int(x), int(r.top() + 2), int(x), int(r.bottom() - 2))
        p.setPen(QColor(TEXT))
        p.drawText(r.adjusted(6, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, self.label)
        p.drawText(r.adjusted(6, 0, -6, 0), Qt.AlignVCenter | Qt.AlignRight,
                   f"{self.hold:5.1f} dB" if self.hold > -100 else "— dB")


class Led(QWidget):
    def __init__(self, color: str = "#e74c3c", parent=None):
        super().__init__(parent)
        self.on = False
        self.color = color
        self.setFixedSize(16, 16)

    def set(self, on: bool) -> None:
        if on != self.on:
            self.on = on
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#000"))
        p.setBrush(QColor(self.color if self.on else "#3a3f48"))
        p.drawEllipse(2, 2, 12, 12)


STYLESHEET = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-size: 13px; }}
QLabel, QCheckBox {{ background: transparent; }}
QGroupBox {{ background: {PANEL}; border: 1px solid #2b303a; border-radius: 8px; margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {MUTED}; font-weight: 600; }}
QPushButton {{ background: #2b303a; border: 1px solid #383e4a; border-radius: 6px; padding: 6px 10px; }}
QPushButton:hover {{ background: #343a46; }}
QPushButton:disabled {{ color: #5c6370; }}
QPushButton#rec {{ background: {ACCENT}; font-size: 16px; font-weight: 700; padding: 12px; border: none; }}
QPushButton#rec:checked {{ background: #2b2b29; color: {ACCENT}; border: 2px solid {ACCENT}; }}
QPushButton#marker {{ text-align: left; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{ background: #0f1115; border: 1px solid #2b303a; border-radius: 5px; padding: 4px; }}
QTextBrowser {{ background: #0f1115; border: 1px solid #2b303a; border-radius: 8px; padding: 10px; font-size: 15px; }}
QListWidget {{ background: #0f1115; border: 1px solid #2b303a; border-radius: 6px; }}
QListWidget::item {{ padding: 6px; }}
QListWidget::item:selected {{ background: #343a46; }}
QLabel#time {{ font-size: 28px; font-weight: 700; font-family: Menlo, monospace; }}
QLabel#alarm {{ background: {ACCENT}; color: white; font-weight: 700; padding: 8px; border-radius: 6px; }}
QLabel#muted {{ color: {MUTED}; }}
QProgressBar {{ border: 1px solid #2b303a; border-radius: 5px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::groove:horizontal {{ height: 4px; background: #3a3a38; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #e8eaed; width: 14px; margin: -6px 0; border-radius: 7px; }}
QWidget#brandbar {{ background: {PANEL}; border-bottom: 2px solid {ACCENT}; }}
QLabel#brandname {{ font-size: 22px; font-weight: 800; letter-spacing: 0.5px; }}
QLabel#brandby {{ color: {MUTED}; font-size: 12px; }}
QTableWidget {{ background: #0f1115; gridline-color: #2b303a; }}
QHeaderView::section {{ background: {PANEL}; padding: 4px; border: none; }}
"""
