"""Point d'entrée de l'application."""
from __future__ import annotations

import sys


def _mac_app_name(name: str) -> None:
    """Affiche « Transcr8 » (et non « Python ») dans la barre de menus du Mac."""
    if sys.platform != "darwin":
        return
    try:
        from Foundation import NSBundle
        info = NSBundle.mainBundle().infoDictionary()
        if info is not None:
            info["CFBundleName"] = name
            info["CFBundleDisplayName"] = name
    except Exception:
        pass


def main() -> None:
    _mac_app_name("Transcr8")
    from transcr8.system.support import setup_logging
    setup_logging()
    from PySide6.QtWidgets import QApplication

    from PySide6.QtGui import QIcon

    from transcr8 import APP_NAME, COMPANY
    from transcr8.config import asset
    from transcr8.ui.main_window import MainWindow
    from transcr8.ui.widgets import STYLESHEET

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(COMPANY)
    app.setOrganizationDomain("captiv8.live")
    app.setWindowIcon(QIcon(str(asset("captiv8.png"))))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
