"""Télécommande HTTP locale (Stream Deck via Bitfocus Companion).

Petit serveur JSON, sans dépendance :

    GET  /api/status                 → état complet (pour les retours visuels)
    POST /api/action/<nom>           → exécute une action (GET accepté aussi,
                                       pratique pour le module « Generic HTTP »)
    GET  /api/actions                → liste des actions

Par défaut le serveur n'écoute que sur 127.0.0.1 (Companion sur le même Mac).
En mode réseau (Companion sur un autre ordinateur), un jeton est exigé :
en-tête « X-Transcr8-Token » ou paramètre « ?token= ».
"""
from __future__ import annotations

import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, unquote, urlparse

log = logging.getLogger(__name__)

DEFAULT_PORT = 8765

# nom → libellé (l'ordre est celui du module Companion)
ACTIONS = {
    "rec_start": "Démarrer l'enregistrement",
    "rec_stop": "Arrêter l'enregistrement (2 appuis en 3 s)",
    "rec_toggle": "Enregistrer / arrêter (2 appuis en 3 s pour arrêter)",
    "questions_start": "Début période de questions",
    "questions_end": "Fin période de questions",
    "questions_toggle": "Période de questions (bascule)",
    "pause": "Pause",
    "resume": "Reprise",
    "pause_toggle": "Pause / reprise (bascule)",
    "next_speaker": "Conférencier suivant",
    "note": "Note (paramètre text)",
    "mute_alarm": "Couper l'alarme de perte de signal",
    "monitor_toggle": "Écoute casque (bascule)",
    "view_toggle": "Affichage verbatim / épuré (bascule)",
    "captions_toggle": "Sortie sous-titres : afficher / masquer",
    "captions_on": "Sortie sous-titres : afficher",
    "captions_off": "Sortie sous-titres : masquer",
}

Handler = Callable[[str, dict], dict]


class RemoteServer:
    """`handler(action, params)` et `status()` sont fournis par l'application.

    Ils sont appelés depuis le fil du serveur : à l'appelant de passer la main
    au fil de l'interface (voir MainWindow._remote_call)."""

    def __init__(self, handler: Handler, status: Callable[[], dict],
                 port: int = DEFAULT_PORT, lan: bool = False, token: str = "",
                 captions: Callable[[int], list] | None = None):
        self.handler, self.status, self.captions = handler, status, captions
        self.port, self.lan, self.token = port, lan, token
        self._srv: ThreadingHTTPServer | None = None

    @property
    def running(self) -> bool:
        return self._srv is not None

    def start(self) -> None:
        if self._srv:
            return
        if self.lan and not self.token:
            raise ValueError("Un jeton est requis pour l'accès réseau.")
        outer = self

        class H(BaseHTTPRequestHandler):
            server_version = "Transcr8"

            def log_message(self, fmt, *args):
                log.debug("remote: " + fmt, *args)

            def _send(self, code: int, obj: dict | str):
                html = isinstance(obj, str)
                body = (obj if html else json.dumps(obj, ensure_ascii=False)).encode()
                self.send_response(code)
                self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self, q: dict) -> bool:
                if not outer.lan:
                    return True
                given = self.headers.get("X-Transcr8-Token") or (q.get("token") or [""])[0]
                return hmac.compare_digest(given.encode(), outer.token.encode())

            def _route(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if not self._authorized(q):
                    return self._send(401, {"ok": False, "error": "jeton invalide"})
                parts = [p for p in u.path.split("/") if p]
                if parts == ["api", "status"]:
                    return self._send(200, outer.status())
                if parts == ["captions"]:
                    from transcr8.captions_page import PAGE
                    return self._send(200, PAGE)
                if parts == ["api", "captions"]:
                    n = max(1, min(50, int((q.get("n") or ["8"])[0] or 8)))
                    return self._send(200, {"items": outer.captions(n) if outer.captions else []})
                if parts == ["api", "actions"]:
                    return self._send(200, {"actions": ACTIONS})
                if len(parts) == 3 and parts[:2] == ["api", "action"]:
                    name = unquote(parts[2])
                    if name not in ACTIONS:
                        return self._send(404, {"ok": False, "error": f"action inconnue : {name}"})
                    params = {k: v[0] for k, v in q.items() if k != "token"}
                    n = int(self.headers.get("Content-Length") or 0)
                    if n:
                        try:
                            params.update(json.loads(self.rfile.read(min(n, 65536)) or b"{}"))
                        except ValueError:
                            return self._send(400, {"ok": False, "error": "JSON invalide"})
                    try:
                        res = outer.handler(name, params) or {}
                    except Exception as e:  # ne jamais tuer le serveur
                        log.exception("action %s", name)
                        return self._send(500, {"ok": False, "error": str(e)})
                    return self._send(200, {"ok": True, **res})
                return self._send(404, {"ok": False, "error": "introuvable"})

            do_GET = do_POST = _route

        host = "0.0.0.0" if self.lan else "127.0.0.1"
        self._srv = ThreadingHTTPServer((host, self.port), H)
        self._srv.daemon_threads = True
        threading.Thread(target=self._srv.serve_forever, name="remote", daemon=True).start()
        log.info("Télécommande sur %s:%d", host, self.port)

    def stop(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None
