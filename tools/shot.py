# -*- coding: utf-8 -*-
"""开发工具：离屏渲染界面截图，用于检查布局。不参与运行时。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
SRC = os.path.join(APP, "src")
sys.path.insert(0, SRC)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from core import paths  # noqa: E402
from ui import theme  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

OUT = os.path.join(os.path.dirname(SRC), "data")
os.makedirs(OUT, exist_ok=True)

app = QApplication([])
theme.apply(app, paths.get_theme_mode())
window = MainWindow()
window.resize(1160, 780)
window.show()


def shot_overview():
    window.grab().save(os.path.join(OUT, "preview_overview.png"))
    window._switch("targets")
    QTimer.singleShot(800, shot_targets)


def shot_targets():
    window.grab().save(os.path.join(OUT, "preview_targets.png"))
    window._switch("override")
    QTimer.singleShot(800, shot_override)


def shot_override():
    window.grab().save(os.path.join(OUT, "preview_override.png"))
    window._switch("nodes")
    QTimer.singleShot(1500, shot_nodes)


def shot_nodes():
    window.grab().save(os.path.join(OUT, "preview_nodes.png"))
    window._switch("settings")
    QTimer.singleShot(800, shot_settings)


def shot_settings():
    window.grab().save(os.path.join(OUT, "preview_settings.png"))
    print("saved previews to", OUT)
    app.quit()


QTimer.singleShot(3000, shot_overview)
app.exec_()
