# -*- coding: utf-8 -*-
"""Main Window: sidebar navigation + top status dots + page stack + thread pool."""
import os
import time

from PyQt5.QtCore import Qt, QThreadPool, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core import checks, paths
from . import theme
from .pages import (
    DiagnosePage, LaunchPage, NodesPage, OverridePage, OverviewPage, SettingsPage,
)
from .widgets import StatusDot, Task

NAV = [
    ("overview", "◉", "总览", "代理链路、运行模式与分流状态一屏看清"),
    ("override", "◈", "覆写", "全局扩展覆写配置：规则模式下国内直连，Gemini / Google 强制走代理"),
    ("nodes", "◎", "节点", "实测节点延迟与 Google / Gemini 地区解锁并多组同步切换"),
    ("launch", "▶", "启动", "带代理参数拉起 Antigravity"),
    ("settings", "⚙", "设置", "端口、系统代理（保留绕过设置）、环境变量"),
    ("diagnose", "✚", "诊断", "逐项检查端口、全局覆写、Gemini 解锁并生成报告"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(paths.APP_NAME)
        self.resize(1160, 780)
        self.setMinimumSize(1020, 690)
        if os.path.isfile(paths.ICON):
            self.setWindowIcon(QIcon(paths.ICON))

        self.pool = QThreadPool.globalInstance()
        self._tasks = 0
        self.snap = {
            "kernel": {
                "ok": False, "port": 0, "mode": "", "ipv6": None,
                "tun": None, "group": "", "node": "", "global_node": "",
            },
            "config": {},
            "sysproxy": {"enable": False, "server": "", "port": None, "override": ""},
            "env": {},
            "procs": {"antigravity": 0, "language_server": 0},
            "override": None,
            "region": None,
            "issues": [],
        }
        settings = paths.load_settings()
        self.target_port = int(settings.get("port", paths.DEFAULT_PORT))

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(24, 20, 24, 20)
        right_box.setSpacing(16)
        right_box.addWidget(self._build_topbar())

        self.stack = QStackedWidget()
        self.pages = {
            "overview": OverviewPage(self),
            "override": OverridePage(self),
            "nodes": NodesPage(self),
            "launch": LaunchPage(self),
            "settings": SettingsPage(self),
            "diagnose": DiagnosePage(self),
        }
        for key, _icon, _title, _hint in NAV:
            self.stack.addWidget(self.pages[key])
        right_box.addWidget(self.stack, 1)
        root.addWidget(right, 1)

        self.nav_buttons[0].setChecked(True)
        self._switch("overview")
        self.refresh(deep=False)
        QTimer.singleShot(600, lambda: self.refresh(deep=True))

    # ---------- 构建 ----------

    def _build_sidebar(self):
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(216)
        box = QVBoxLayout(side)
        box.setContentsMargins(16, 20, 16, 16)
        box.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel("PC")
        logo.setObjectName("BrandLogo")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(40, 40)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("Proxy Console")
        title.setObjectName("BrandTitle")
        sub = QLabel("Clash & Rule Override")
        sub.setObjectName("BrandSub")
        names.addWidget(title)
        names.addWidget(sub)
        brand.addLayout(names)
        brand.addStretch(1)
        box.addLayout(brand)
        box.addSpacing(18)

        self.nav_buttons = []
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, (key, icon, label, _hint) in enumerate(NAV):
            btn = QPushButton("%s   %s" % (icon, label))
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self._switch(k))
            self.nav_group.addButton(btn, index)
            self.nav_buttons.append(btn)
            box.addWidget(btn)

        box.addStretch(1)
        version = QLabel("v1.1 · Proxy Console")
        version.setObjectName("Version")
        box.addWidget(version)
        return side

    def _build_topbar(self):
        bar = QFrame()
        bar.setObjectName("TopBar")
        box = QHBoxLayout(bar)
        box.setContentsMargins(0, 0, 0, 0)

        left = QVBoxLayout()
        left.setSpacing(2)
        self.page_title = QLabel("总览")
        self.page_title.setObjectName("PageTitle")
        self.page_hint = QLabel("代理链路、运行模式与分流状态一屏看清")
        self.page_hint.setObjectName("PageHint")
        left.addWidget(self.page_title)
        left.addWidget(self.page_hint)
        box.addLayout(left, 1)

        self.dot_kernel = StatusDot(theme.MUTED)
        self.dot_rules = StatusDot(theme.MUTED)
        self.dot_proxy = StatusDot(theme.MUTED)
        self.dot_region = StatusDot(theme.MUTED)
        for text, dot in (
            ("内核", self.dot_kernel),
            ("覆写", self.dot_rules),
            ("代理", self.dot_proxy),
            ("Gemini", self.dot_region),
        ):
            wrap = QHBoxLayout()
            wrap.setSpacing(6)
            wrap.addWidget(dot)
            label = QLabel(text)
            label.setObjectName("PageHint")
            wrap.addWidget(label)
            box.addLayout(wrap)
            box.addSpacing(6)

        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(lambda: self.refresh(deep=True))
        box.addWidget(self.btn_refresh)
        return bar

    # ---------- 行为 ----------

    def _switch(self, key):
        keys = [k for k, _i, _t, _h in NAV]
        if key not in keys:
            return
        index = keys.index(key)
        self.stack.setCurrentIndex(index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)
        for _k, _i, title, hint in NAV:
            if _k == key:
                self.page_title.setText(title)
                self.page_hint.setText(hint)
        if key == "nodes":
            self.pages["nodes"].reload()
        elif key == "override":
            self.pages["override"].reload_from_disk()

    def run_task(self, fn, on_done=None, on_error=None):
        task = Task(fn)
        if on_done is not None:
            task.signals.done.connect(on_done)
        task.signals.error.connect(on_error or (lambda msg: self.log("操作失败：" + msg)))
        task.signals.done.connect(self._task_finished)
        task.signals.error.connect(self._task_errored)
        self._tasks += 1
        self.btn_refresh.setEnabled(False)
        self.pool.start(task)

    def _task_finished(self, _result):
        self._tasks = max(0, self._tasks - 1)
        if self._tasks == 0:
            self.btn_refresh.setEnabled(True)

    def _task_errored(self, _message):
        self._task_finished(None)

    def log(self, text):
        line = "%s  %s" % (time.strftime("%H:%M:%S"), text)
        page = self.pages.get("launch")
        if page is not None and hasattr(page, "log"):
            page.log.add(line)

    def refresh(self, deep=False):
        keep_region = self.snap.get("region")

        def work():
            return checks.snapshot(deep=deep)

        def done(snap):
            if not deep and snap.get("region") is None and keep_region is not None:
                snap["region"] = keep_region
            self.snap = snap
            for page in self.pages.values():
                if hasattr(page, "update_state"):
                    page.update_state(snap)
            self._update_dots(snap)

        self.run_task(work, done)

    def _update_dots(self, snap):
        kernel = snap["kernel"]
        self.dot_kernel.set_color(theme.ACCENT if kernel["ok"] else theme.DANGER)

        ov = snap.get("override") or {}
        rules_ok = bool(ov.get("all_active")) and not bool(ov.get("bypass_conflicts"))
        self.dot_rules.set_color(theme.ACCENT if (kernel["ok"] and rules_ok) else theme.WARN)

        sysproxy = snap["sysproxy"]
        proxy_ok = sysproxy["enable"] and sysproxy["port"] == kernel.get("port")
        self.dot_proxy.set_color(theme.ACCENT if proxy_ok else theme.WARN)

        region = snap.get("region")
        if region is None:
            self.dot_region.set_color(theme.MUTED)
        elif region.get("ok"):
            self.dot_region.set_color(theme.ACCENT)
        else:
            self.dot_region.set_color(theme.DANGER)
