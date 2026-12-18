# -*- coding: utf-8 -*-
"""通用控件与后台任务。"""
from PyQt5.QtCore import QObject, QRunnable, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QFrame, QLabel, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme


class TaskSignals(QObject):
    done = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(object)


class Task(QRunnable):
    """把阻塞操作丢到线程池，结果用信号回主线程。"""

    def __init__(self, fn, report_progress=False):
        super().__init__()
        self.fn = fn
        self.report_progress = report_progress
        self.signals = TaskSignals()
        self.setAutoDelete(True)

    def run(self):
        try:
            if self.report_progress:
                result = self.fn(self.signals.progress.emit)
            else:
                result = self.fn()
        except Exception as exc:  # noqa: BLE001
            self.signals.error.emit(str(exc))
            return
        self.signals.done.emit(result)


class Card(QFrame):
    def __init__(self, title=None, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(16, 14, 16, 14)
        self._box.setSpacing(8)
        if title:
            label = QLabel(title)
            label.setObjectName("CardTitle")
            self._box.addWidget(label)

    def box(self):
        return self._box


class StatTile(Card):
    def __init__(self, title, value="—", sub="", parent=None):
        super().__init__(title=title, parent=parent)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("BigNum")
        self.sub_label = QLabel(sub)
        self.sub_label.setObjectName("TileSub")
        self.sub_label.setWordWrap(True)
        self.box().addWidget(self.value_label)
        self.box().addWidget(self.sub_label)

    def set(self, value, sub=None):
        self.value_label.setText(str(value))
        if sub is not None:
            self.sub_label.setText(sub)


class StatusDot(QWidget):
    def __init__(self, color=None, size=10, parent=None):
        super().__init__(parent)
        self._color = QColor(color or theme.ACCENT)
        self._size = size
        self.setFixedSize(size + 4, size + 4)

    def set_color(self, color):
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(2, 2, self._size, self._size)
        painter.end()


class LogView(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Log")
        self.setReadOnly(True)
        self.setMaximumBlockCount(600)
        self.setMinimumHeight(110)
        self.setFrameShape(QFrame.NoFrame)
        self._sync_surface()

    def _sync_surface(self):
        # Qt 视口默认偏黑：与 Card 同色，消除灰底套黑底
        self.setStyleSheet(
            "QPlainTextEdit#Log, QPlainTextEdit#Log QWidget {"
            " background: %s; color: %s; border: 1px solid %s; border-radius: 9px;"
            " font-family: Consolas, 'Courier New'; font-size: 12px; padding: 6px; }"
            % (theme.SURFACE, theme.MUTED, theme.BORDER)
        )

    def refresh_theme(self):
        self._sync_surface()

    def add(self, text):
        self.appendPlainText(text)


def button(text, kind="ghost", parent=None):
    btn = QPushButton(text, parent)
    if kind == "primary":
        btn.setObjectName("PrimaryBtn")
    elif kind == "danger":
        btn.setObjectName("DangerBtn")
    else:
        btn.setObjectName("GhostBtn")
    btn.setCursor(Qt.PointingHandCursor)
    btn.setMinimumHeight(32)
    btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return btn


class Badge(QLabel):
    def __init__(self, text="", level="ok", parent=None):
        super().__init__(text, parent)
        self._level = level
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setWordWrap(True)
        self.setMinimumHeight(22)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.set_level(level)

    def set_level(self, level):
        self._level = level
        bg, fg = theme.badge_colors(level)
        self.setStyleSheet(
            "QLabel { background: %s; color: %s; border-radius: 7px; "
            "padding: 4px 10px; font-size: 11px; font-weight: 600; }" % (bg, fg)
        )

    def refresh_theme(self):
        self.set_level(self._level)
