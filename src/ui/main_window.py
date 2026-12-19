# -*- coding: utf-8 -*-
"""Main Window: sidebar navigation + top status dots + page stack + thread pool."""
import os
import time

from PyQt5.QtCore import Qt, QThreadPool, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from core import checks, paths
from . import theme
from .pages import (
    DiagnosePage, NodesPage, OverridePage, OverviewPage, SettingsPage,
    TargetsPage,
)
from .widgets import Badge, LogView, StatusDot, Task

NAV = [
    ("overview", "◉", "总览", "代理链路、运行模式与分流状态一屏看清"),
    ("targets", "⬡", "目标", "地区完整性 / Codex / ChatGPT / Claude：测网络、应用或移除强制代理规则"),
    ("override", "◈", "覆写", "全局扩展覆写：规则模式国内直连，按目标合并的域名强制走代理"),
    ("nodes", "◎", "节点", "实测延迟与地区完整性 / Codex / ChatGPT / Claude 连通并多组同步切换"),
    ("settings", "⚙", "设置", "外观主题、端口、系统代理（保留绕过设置）、环境变量"),
    ("diagnose", "✚", "诊断", "逐项检查端口、全局覆写、多目标连通并生成报告"),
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
            "procs": {
                "clients": [],
                "total": 0,
                "antigravity": 0,
                "language_server": 0,
            },
            "override": None,
            "region": None,
            "chrome": None,
            "issues": [],
        }
        settings = paths.load_settings()
        self.target_port = int(settings.get("port", paths.DEFAULT_PORT))
        self.theme_mode = paths.get_theme_mode()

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
            "targets": TargetsPage(self),
            "override": OverridePage(self),
            "nodes": NodesPage(self),
            "settings": SettingsPage(self),
            "diagnose": DiagnosePage(self),
        }
        for key, _icon, _title, _hint in NAV:
            self.stack.addWidget(self.pages[key])
        right_box.addWidget(self.stack, 1)
        root.addWidget(right, 1)

        self.nav_buttons[0].setChecked(True)
        self._switch("overview")
        self._sync_theme_button()
        self.refresh(deep=False)
        QTimer.singleShot(600, lambda: self.refresh(deep=True))

    # ---------- 构建 ----------

    def _build_sidebar(self):
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(228)
        box = QVBoxLayout(side)
        box.setContentsMargins(14, 18, 14, 14)
        box.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel("AI")
        logo.setObjectName("BrandLogo")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(40, 40)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel(paths.APP_NAME)
        title.setObjectName("BrandTitle")
        sub = QLabel(paths.APP_TAGLINE)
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
        version = QLabel("v1.2 · %s" % paths.APP_NAME_EN)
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
        self.page_hint.setWordWrap(True)
        left.addWidget(self.page_title)
        left.addWidget(self.page_hint)
        box.addLayout(left, 1)

        self.dot_kernel = StatusDot(theme.MUTED)
        self.dot_rules = StatusDot(theme.MUTED)
        self.dot_proxy = StatusDot(theme.MUTED)
        self.dot_region = StatusDot(theme.MUTED)
        for text, tip, dot in (
            ("内核", "Clash 内核", self.dot_kernel),
            ("覆写", "全局扩展覆写", self.dot_rules),
            ("代理", "系统代理", self.dot_proxy),
            ("地区", "地区完整性（Gemini / Google）", self.dot_region),
        ):
            wrap = QWidget()
            wrap.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.setSpacing(4)
            wl.addWidget(dot)
            label = QLabel(text)
            label.setObjectName("PageHint")
            label.setToolTip(tip)
            wl.addWidget(label)
            box.addWidget(wrap)
            box.addSpacing(4)

        self.btn_theme = QPushButton("亮色")
        self.btn_theme.setObjectName("GhostBtn")
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.setMinimumHeight(32)
        self.btn_theme.setToolTip("切换亮色 / 暗色主题")
        self.btn_theme.clicked.connect(self._toggle_theme)
        box.addWidget(self.btn_theme)

        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setMinimumHeight(32)
        self.btn_refresh.clicked.connect(lambda: self.refresh(deep=True))
        box.addWidget(self.btn_refresh)
        return bar

    # ---------- 主题 ----------

    def _sync_theme_button(self):
        if self.theme_mode == "light":
            self.btn_theme.setText("暗色")
            self.btn_theme.setToolTip("切换到暗色主题")
        else:
            self.btn_theme.setText("亮色")
            self.btn_theme.setToolTip("切换到亮色主题")

    def _toggle_theme(self):
        self.apply_theme("light" if self.theme_mode == "dark" else "dark")

    def apply_theme(self, mode):
        mode = "light" if str(mode).lower() == "light" else "dark"
        self.theme_mode = mode
        paths.save_settings({"theme": mode}, merge=True)
        app = QApplication.instance()
        theme.apply(app, mode)
        self._sync_theme_button()
        # 刷新 Badge / Log 的 inline 配色（Qt 视口不吃全局 QSS 时）
        for page in self.pages.values():
            if hasattr(page, "refresh_theme"):
                page.refresh_theme()
            for badge in page.findChildren(Badge):
                badge.refresh_theme()
            for log in page.findChildren(LogView):
                log.refresh_theme()
        if self.snap:
            self._update_dots(self.snap)
        settings = self.pages.get("settings")
        if settings is not None and hasattr(settings, "theme_combo"):
            idx = 0 if mode == "dark" else 1
            settings.theme_combo.blockSignals(True)
            settings.theme_combo.setCurrentIndex(idx)
            settings.theme_combo.blockSignals(False)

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
            # 切回节点页保留已测延迟/完整性；仅首次或列表空时全量 reload
            self.pages["nodes"].on_page_enter()
        elif key == "override":
            self.pages["override"].reload_from_disk()
        elif key == "targets":
            self.pages["targets"]._refresh_checks()

    def run_task(self, fn, on_done=None, on_error=None, on_progress=None):
        task = Task(fn, report_progress=on_progress is not None)
        if on_done is not None:
            task.signals.done.connect(on_done)
        if on_progress is not None:
            task.signals.progress.connect(on_progress)
        task.signals.error.connect(on_error or (lambda msg: self.log("操作失败：" + msg)))
        task.signals.done.connect(self._task_finished)
        task.signals.error.connect(self._task_errored)
        self._tasks += 1
        self.btn_refresh.setEnabled(False)
        self.pool.start(task)

    def goto_nodes_and_find(self):
        """总览锁区时跳到节点页并触发「测合格并切换」。"""
        for i, (key, *_rest) in enumerate(NAV):
            if key == "nodes":
                self.nav_buttons[i].setChecked(True)
                break
        page = self.pages.get("nodes")
        if page is not None:
            page._pending_find = True
        self._switch("nodes")

    def _task_finished(self, _result):
        self._tasks = max(0, self._tasks - 1)
        if self._tasks == 0:
            self.btn_refresh.setEnabled(True)

    def _task_errored(self, _message):
        self._task_finished(None)

    def log(self, text):
        # 操作结果已通过刷新与弹窗反馈；保留接口供各页调用
        _ = "%s  %s" % (time.strftime("%H:%M:%S"), text)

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
