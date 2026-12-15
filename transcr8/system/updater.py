"""Mise à jour en un clic, depuis le dépôt GitHub privé de Captiv8.

1. On compare la version installée (le commit noté dans .transcr8_commit) au dernier commit de main.
2. On télécharge l'archive du code, puis on lance « Installer Transcr8 » en mode automatique dans
   le Terminal. L'installateur garde les modèles déjà téléchargés et rouvre Transcr8 à la fin.

Le dépôt est privé : il faut un jeton GitHub en lecture seule. Le jeton est rangé dans le
trousseau macOS (Keychain), jamais dans les réglages ni dans le journal. Les sessions, voix,
lexiques et réglages ne sont pas touchés par la mise à jour.
"""
from __future__ import annotations

import io
import json
import logging
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

REPO = "fredchicoine/transcr8"
BRANCH = "main"
API = "https://api.github.com"
KEYCHAIN_SERVICE = "Transcr8-GitHub"
MARK = ".transcr8_commit"
CODE_ROOT = Path(__file__).resolve().parents[2]    # dossier qui contient « transcr8/ »

Opener = Callable[[urllib.request.Request], bytes]


def _open(req: urllib.request.Request) -> bytes:
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


_opener: Opener = _open


# ---------------------------------------------------------------- jeton (trousseau macOS)
def get_token() -> str:
    if sys.platform != "darwin":
        return ""
    try:
        out = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def set_token(token: str) -> bool:
    if sys.platform != "darwin":
        return False
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", "transcr8",
                        "-w", token.strip()], capture_output=True, timeout=10)
    return r.returncode == 0


def forget_token() -> None:
    if sys.platform == "darwin":
        subprocess.run(["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE],
                       capture_output=True, timeout=10)


# ---------------------------------------------------------------- versions
@dataclass
class Latest:
    sha: str
    message: str
    date: str


class UpdateError(Exception):
    pass


def _req(url: str, token: str) -> urllib.request.Request:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
         "User-Agent": "Transcr8-updater"}
    if token:   # dépôt public : aucun jeton requis
        h["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=h)


def _call(url: str, token: str) -> bytes:
    try:
        return _opener(_req(url, token))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise UpdateError("Le jeton GitHub est refusé (expiré ou sans accès au dépôt).") from e
        if e.code == 404:
            raise UpdateError("Dépôt introuvable : le jeton n'a pas accès à « transcr8 ».") from e
        raise UpdateError(f"GitHub a répondu {e.code}.") from e
    except urllib.error.URLError as e:
        raise UpdateError("Pas de connexion Internet.") from e


def installed_sha(root: Path = CODE_ROOT) -> str:
    try:
        return (root / MARK).read_text().strip()
    except OSError:
        return ""


def latest(token: str) -> Latest:
    d = json.loads(_call(f"{API}/repos/{REPO}/commits/{BRANCH}", token))
    c = d.get("commit", {})
    return Latest(d["sha"], (c.get("message") or "").splitlines()[0] if c.get("message") else "",
                  (c.get("committer") or {}).get("date", "")[:10])


def changes_since(token: str, old: str, new: str) -> list[str]:
    """Titres des changements entre la version installée et la dernière (au plus 30)."""
    if not old:
        return []
    try:
        d = json.loads(_call(f"{API}/repos/{REPO}/compare/{old}...{new}", token))
    except UpdateError:
        return []
    return [c["commit"]["message"].splitlines()[0] for c in d.get("commits", [])][-30:][::-1]


# ---------------------------------------------------------------- téléchargement
def download(token: str, sha: str, dest: Path | None = None) -> Path:
    """Télécharge et décompresse le code ; renvoie le dossier qui contient l'installateur."""
    data = _call(f"{API}/repos/{REPO}/zipball/{sha}", token)
    dest = Path(dest or tempfile.mkdtemp(prefix="transcr8-maj-"))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for m in z.infolist():
            target = (dest / m.filename).resolve()
            if not str(target).startswith(str(dest.resolve())):   # archive mal formée
                raise UpdateError("Archive de mise à jour invalide.")
        z.extractall(dest)
    roots = [p for p in dest.iterdir() if p.is_dir() and (p / "Installer Transcr8.command").is_file()]
    if not roots:
        raise UpdateError("L'archive ne contient pas l'installateur.")
    src = roots[0]
    (src / MARK).write_text(sha + "\n")
    return src


def launch_installer(src: Path) -> None:
    """Ouvre l'installateur en mode automatique dans le Terminal (il rouvre Transcr8 à la fin)."""
    inst = src / "Installer Transcr8.command"
    inst.chmod(0o755)
    wrapper = src / "Mise à jour Transcr8.command"
    wrapper.write_text("#!/bin/bash\n# Attend la fermeture de Transcr8, puis installe sans poser de question.\n"
                       "sleep 3\nexport TRANSCR8_AUTO=1\n"
                       f"exec /bin/bash {json.dumps(str(inst))}\n")
    wrapper.chmod(0o755)
    subprocess.Popen(["open", "-a", "Terminal", str(wrapper)])
