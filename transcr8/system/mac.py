"""Intégrations macOS : empêcher la mise en veille, espace disque."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


class SleepGuard:
    """Empêche la mise en veille du Mac pendant l'enregistrement (caffeinate)."""

    def __init__(self):
        self._p: subprocess.Popen | None = None

    def start(self) -> None:
        if sys.platform == "darwin" and self._p is None:
            # -i : pas de veille système ; -m : disque actif ; -s : sur secteur
            self._p = subprocess.Popen(["caffeinate", "-ims"])

    def stop(self) -> None:
        if self._p is not None:
            self._p.terminate()
            self._p = None


def free_bytes(path: Path) -> int:
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free
