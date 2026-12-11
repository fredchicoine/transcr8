"""Point d'entrée de l'application."""
from __future__ import annotations

import sys


def main() -> None:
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
