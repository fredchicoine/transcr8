"""Écrans du Mac : liste, résolutions et fréquences proposées, changement de mode.

Les Mac sortent en balayage progressif (p). Pour du 1080i 59,94 vers un switcher SDI, on sort en
1920 × 1080 à 59,94 Hz et un convertisseur (Blackmagic, Decimator…) fait l'entrelacement.
Si l'écran annonce lui-même des modes entrelacés, ils sont listés avec « i ».
"""
from __future__ import annotations

import sys
from dataclasses import dataclass

INTERLACED_FLAG = 0x00000002   # kDisplayModeInterlacedFlag (IOGraphicsTypes.h)


@dataclass
class DisplayMode:
    width: int
    height: int
    refresh: float              # Hz ; 0 = inconnu (écran intégré)
    interlaced: bool = False
    pixel_width: int = 0
    pixel_height: int = 0
    ref: object = None          # objet CGDisplayMode (Mac)

    @property
    def label(self) -> str:
        hz = f"{self.refresh:.2f}".rstrip("0").rstrip(".").replace(".", ",") if self.refresh else "auto"
        scan = "i" if self.interlaced else "p"
        lines = self.height
        hidpi = " (Retina)" if self.pixel_width and self.pixel_width != self.width else ""
        return f"{self.width} × {self.height}  ·  {lines}{scan} {hz} Hz{hidpi}"

    @property
    def key(self) -> str:
        return f"{self.width}x{self.height}@{self.refresh:.3f}{'i' if self.interlaced else 'p'}"


def _quartz():
    if sys.platform != "darwin":
        return None
    try:
        import Quartz
        return Quartz
    except Exception:
        return None


def display_id_for(geometry) -> int | None:
    """Associe un écran Qt (QRect global, en points) à son identifiant CoreGraphics."""
    Q = _quartz()
    if Q is None:
        return None
    err, ids, n = Q.CGGetActiveDisplayList(16, None, None)
    for did in ids[:n]:
        b = Q.CGDisplayBounds(did)
        if (int(b.origin.x), int(b.origin.y), int(b.size.width), int(b.size.height)) == \
                (geometry.x(), geometry.y(), geometry.width(), geometry.height()):
            return int(did)
    return None


def _mode(Q, m) -> DisplayMode:
    return DisplayMode(int(Q.CGDisplayModeGetWidth(m)), int(Q.CGDisplayModeGetHeight(m)),
                       float(Q.CGDisplayModeGetRefreshRate(m)),
                       bool(Q.CGDisplayModeGetIOFlags(m) & INTERLACED_FLAG),
                       int(Q.CGDisplayModeGetPixelWidth(m)), int(Q.CGDisplayModeGetPixelHeight(m)), m)


def modes(display_id: int | None) -> list[DisplayMode]:
    """Modes proposés par l'écran (les plus utiles en télé d'abord : 1080, 720, 2160…)."""
    Q = _quartz()
    if Q is None or display_id is None:
        return []
    opts = {Q.kCGDisplayShowDuplicateLowResolutionModes: True}
    seen, out = set(), []
    for m in Q.CGDisplayCopyAllDisplayModes(display_id, opts) or []:
        if not Q.CGDisplayModeIsUsableForDesktopGUI(m):
            continue
        dm = _mode(Q, m)
        if dm.key in seen:
            continue
        seen.add(dm.key)
        out.append(dm)
    broadcast = {(1920, 1080): 0, (1280, 720): 1, (3840, 2160): 2, (720, 486): 3, (720, 576): 4}
    out.sort(key=lambda d: (broadcast.get((d.width, d.height), 9), -d.width, -d.height, -d.refresh))
    return out


def current_mode(display_id: int | None) -> DisplayMode | None:
    Q = _quartz()
    if Q is None or display_id is None:
        return None
    m = Q.CGDisplayCopyDisplayMode(display_id)
    return _mode(Q, m) if m is not None else None


def set_mode(display_id: int, mode: DisplayMode) -> bool:
    """Applique le mode pour cette session macOS seulement (rétabli à la fermeture de session)."""
    Q = _quartz()
    if Q is None or mode.ref is None:
        return False
    err, cfg = Q.CGBeginDisplayConfiguration(None)
    if err:
        return False
    Q.CGConfigureDisplayWithDisplayMode(cfg, display_id, mode.ref, None)
    return Q.CGCompleteConfiguration(cfg, Q.kCGConfigureForSession) == 0


def raise_above_menu_bar(widget) -> None:
    """Place la fenêtre de sous-titres au-dessus de la barre de menus et du Dock (Mac)."""
    if sys.platform != "darwin":
        return
    try:
        import objc
        from AppKit import NSScreenSaverWindowLevel
        view = objc.objc_object(c_void_p=int(widget.winId()))
        win = view.window()
        win.setLevel_(NSScreenSaverWindowLevel)
        win.setCollectionBehavior_(1 << 0 | 1 << 4)     # tous les bureaux, ignoré par Exposé
        win.setHidesOnDeactivate_(False)
    except Exception:
        pass
