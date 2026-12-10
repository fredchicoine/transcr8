"""Génère packaging/Transcr8.icns (Mac uniquement : utilise iconutil)."""
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath

app = QGuiApplication(sys.argv)
out = Path(__file__).parent / "Transcr8.icns"
with tempfile.TemporaryDirectory() as d:
    iconset = Path(d) / "Transcr8.iconset"
    iconset.mkdir()
    for size in (16, 32, 64, 128, 256, 512, 1024):
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
        path = QPainterPath()
        path.addRoundedRect(r, size * 0.2, size * 0.2)
        p.fillPath(path, QColor("#16181d"))
        p.setPen(QColor("#ff5a36"))
        f = QFont("Helvetica Neue", int(size * 0.42), QFont.Bold)
        p.setFont(f)
        p.drawText(r, Qt.AlignCenter, "T8")
        p.end()
        for scale, name in ((1, f"icon_{size}x{size}.png"), (2, f"icon_{size // 2}x{size // 2}@2x.png")):
            if scale == 2 and size >= 32:
                img.save(str(iconset / name))
            elif scale == 1 and size <= 512:
                img.save(str(iconset / name))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
print("Icône :", out)
