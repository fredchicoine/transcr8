"""Icône de l'application à partir du logo Captiv8 (même méthode que Messag8).
Mac uniquement : utilise sips et iconutil."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src = ROOT / "transcr8" / "assets" / "captiv8.png"
out = ROOT / "packaging" / "Transcr8.icns"
with tempfile.TemporaryDirectory() as d:
    iconset = Path(d) / "AppIcon.iconset"
    iconset.mkdir()
    for s in (16, 32, 128, 256, 512):
        for size, name in ((s, f"icon_{s}x{s}.png"), (s * 2, f"icon_{s}x{s}@2x.png")):
            subprocess.run(["sips", "-z", str(size), str(size), str(src), "--out", str(iconset / name)],
                           check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
print("Icône :", out)
