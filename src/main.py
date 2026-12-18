# -*- coding: utf-8 -*-
"""Entry point: AI 代理工坊 (AI Proxy Studio)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QFont, QIcon  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from core import paths  # noqa: E402
from ui import theme  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName(paths.APP_NAME)
    paths.ensure_dirs()
    theme.apply(app, paths.get_theme_mode())
    app.setFont(QFont("Microsoft YaHei UI", 9))
    if os.path.isfile(paths.ICON):
        app.setWindowIcon(QIcon(paths.ICON))

    window = MainWindow()
    if "--page" in sys.argv:
        try:
            window._switch(sys.argv[sys.argv.index("--page") + 1])
        except Exception:
            pass
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
