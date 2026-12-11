# -*- coding: utf-8 -*-
"""五个页面：总览 / 启动 / 节点 / 设置 / 诊断。"""
import re
import time
from concurrent.futures import ThreadPoolExecutor

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core import actions, checks, clash_api, paths
from . import theme
from .widgets import Card, LogView, StatTile, button

_EMOJI_RE = re.compile("[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")


def pretty(text):
    """去掉国旗/emoji：YaHei 不含彩色 emoji，国旗会退化成 sg / jp 字母。"""
    cleaned = _EMOJI_RE.sub("", str(text or "")).strip()
    return cleaned or str(text or "").strip()


_NOT_NODE = {"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL"}
_NOT_NODE_HINTS = ("到期时间", "已用：", "剩余", "套餐", "流量", "官网")


def _is_node(name):
    """过滤 GLOBAL 组里混入的内置策略与订阅信息行。"""
    if name in _NOT_NODE:
        return False
    return not any(hint in name for hint in _NOT_NODE_HINTS)


def _table(headers, stretch=0):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    for i in range(len(headers)):
        mode = QHeaderView.Stretch if i == stretch else QHeaderView.ResizeToContents
        table.horizontalHeader().setSectionResizeMode(i, mode)
    return table


def _cell(text):
    item = QTableWidgetItem("" if text is None else str(text))
    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    return item


def _env_port(value):
    if not value:
        return None
    tail = value.rsplit(":", 1)
    if len(tail) == 2 and tail[1].strip().isdigit():
        return int(tail[1].strip())
    return None


# 每一路端口「谁在读 / 指错会怎样」，显示在端口表的「作用」列与悬停提示里
PORT_ROLES = {
    "内核 /configs": (
        "基准",
        "Clash 内核实际监听的端口，其余三路都应向它看齐。",
    ),
    "config.yaml": (
        "下次启动",
        "Clash Verge 重启时读这里。不一致会在重启后回到旧端口，导致再次错配。",
    ),
    "系统代理 WinINET": (
        "浏览器 / 微信",
        "大多数桌面软件只认系统代理。这里指错，这些软件就上不了网。",
    ),
    "环境变量 HTTP_PROXY": (
        "Antigravity",
        "Antigravity 的 Go 进程只读环境变量，不读系统代理。这里指错会报网络错误。",
    ),
}


class OverviewPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        self.banner = QFrame()
        self.banner.setObjectName("BannerOk")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(18, 14, 18, 14)
        left = QVBoxLayout()
        left.setSpacing(3)
        self.banner_title = QLabel("正在读取状态…")
        self.banner_title.setObjectName("BannerTitle")
        self.banner_sub = QLabel("")
        self.banner_sub.setObjectName("BannerSub")
        left.addWidget(self.banner_title)
        left.addWidget(self.banner_sub)
        bl.addLayout(left, 1)
        self.btn_repair = button("一键修复", "primary")
        self.btn_repair.clicked.connect(self._repair)
        bl.addWidget(self.btn_repair)
        root.addWidget(self.banner)

        grid = QHBoxLayout()
        grid.setSpacing(12)
        self.tile_port = StatTile("Clash 混合端口", "—")
        self.tile_node = StatTile("出口节点", "—")
        self.tile_proxy = StatTile("系统代理", "—")
        self.tile_proc = StatTile("目标程序", "—")
        for tile in (self.tile_port, self.tile_node, self.tile_proxy, self.tile_proc):
            grid.addWidget(tile, 1)
        root.addLayout(grid)

        body = QHBoxLayout()
        body.setSpacing(12)
        port_card = Card("端口一致性（四路对比）")
        self.port_table = _table(["来源", "端口", "状态", "作用 / 谁在读"], stretch=3)
        self.port_table.setMinimumHeight(168)
        port_card.box().addWidget(self.port_table)
        tip = QLabel("四路必须一致：任一路指错，读它的程序就上不了网。悬停可看详细说明。")
        tip.setObjectName("PageHint")
        tip.setWordWrap(True)
        port_card.box().addWidget(tip)
        body.addWidget(port_card, 3)

        issue_card = Card("当前问题")
        self.issue_table = _table(["级别", "说明与建议"], stretch=1)
        self.issue_table.setWordWrap(True)
        self.issue_table.setMinimumHeight(168)
        issue_card.box().addWidget(self.issue_table)
        body.addWidget(issue_card, 2)
        root.addLayout(body, 1)

    def _repair(self):
        port = int(getattr(self.app, "target_port", paths.DEFAULT_PORT))
        self.btn_repair.setEnabled(False)
        self.btn_repair.setText("修复中…")

        def work():
            logs, ok = actions.repair(port)
            return logs, ok

        def done(result):
            logs, ok = result
            self.btn_repair.setEnabled(True)
            self.btn_repair.setText("一键修复")
            for line in logs:
                self.app.log(line)
            self.app.refresh()
            if not ok:
                QMessageBox.warning(self, "部分失败", "\n".join(logs))

        self.app.run_task(work, done)

    def update_state(self, snap):
        kernel = snap["kernel"]
        issues = snap["issues"]
        fails = [i for i in issues if i["level"] == "fail"]
        warns = [i for i in issues if i["level"] == "warn"]

        if not kernel["ok"]:
            style, title = "BannerBad", "内核不可达"
            sub = kernel.get("err", "")
        elif fails:
            style = "BannerBad"
            title = "发现 %d 项需要修复" % len(fails)
            sub = "%s：%s" % (fails[0]["layer"], fails[0]["msg"])
        elif warns:
            style = "BannerWarn"
            title = "有 %d 项提醒" % len(warns)
            sub = warns[0]["msg"]
        else:
            style = "BannerOk"
            title = "链路就绪"
            sub = "四路端口一致，代理可用"
        self.banner.setObjectName(style)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner_title.setText(title)
        self.banner_sub.setText(sub)

        self.tile_port.set(
            kernel.get("port") or "—",
            "%s · ipv6 %s · TUN %s" % (
                kernel.get("mode", "") or "—",
                "开（有泄露风险）" if kernel.get("ipv6") else "关",
                "开" if kernel.get("tun") else "关",
            ),
        )
        self.tile_node.set(pretty(kernel.get("node") or "—"), "可在「节点」页实测并切换")
        sysproxy = snap["sysproxy"]
        self.tile_proxy.set("开" if sysproxy["enable"] else "关", sysproxy["server"] or "未设置")
        procs = snap["procs"]
        self.tile_proc.set(procs["antigravity"], "language_server %d 个" % procs["language_server"])

        target = kernel.get("port") or paths.DEFAULT_PORT
        env_port = _env_port(snap["env"].get("HTTP_PROXY"))
        rows = [
            ("内核 /configs", kernel.get("port"), kernel["ok"]),
            ("config.yaml", snap["config"].get("port"), snap["config"].get("exists")),
            ("系统代理 WinINET", sysproxy["port"], sysproxy["enable"]),
            ("环境变量 HTTP_PROXY", env_port, bool(env_port)),
        ]
        self.port_table.setRowCount(len(rows))
        for r, (name, port, ok) in enumerate(rows):
            role, detail = PORT_ROLES.get(name, ("—", ""))
            self.port_table.setItem(r, 0, _cell(name))
            self.port_table.setItem(r, 1, _cell(port if port else "—"))
            if not ok:
                state, color = "未就绪", theme.DANGER
            elif port is not None and int(port) == int(target):
                state, color = "一致", theme.ACCENT
            else:
                state, color = "不一致", theme.DANGER
            cell = _cell(state)
            cell.setForeground(QColor(color))
            self.port_table.setItem(r, 2, cell)
            self.port_table.setItem(r, 3, _cell(role))
            for c in range(4):
                item = self.port_table.item(r, c)
                if item:
                    item.setToolTip("%s\n%s" % (name, detail))

        self.issue_table.setRowCount(len(issues))
        level_text = {"fail": "错误", "warn": "提醒", "info": "提示"}
        level_color = {"fail": theme.DANGER, "warn": theme.WARN, "info": theme.MUTED}
        for r, issue in enumerate(issues):
            first = _cell(level_text.get(issue["level"], "提示"))
            first.setForeground(QColor(level_color.get(issue["level"], theme.MUTED)))
            self.issue_table.setItem(r, 0, first)
            text = "[%s] %s" % (issue["layer"], issue["msg"])
            if issue["fix"]:
                text += "　→ " + issue["fix"]
            item = _cell(text)
            item.setToolTip(text)
            self.issue_table.setItem(r, 1, item)
        self.issue_table.resizeRowsToContents()


class LaunchPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        info = Card("启动参数")
        self.summary = QLabel("…")
        self.summary.setWordWrap(True)
        info.box().addWidget(self.summary)
        row = QHBoxLayout()
        row.addWidget(QLabel("bypass 列表"))
        self.bypass = QLineEdit(paths.DEFAULT_BYPASS)
        row.addWidget(self.bypass, 1)
        info.box().addLayout(row)
        options = QHBoxLayout()
        self.chk_quic = QCheckBox("禁用 QUIC（--disable-quic，防止 UDP 443 绕过代理）")
        self.chk_quic.setChecked(True)
        options.addWidget(self.chk_quic)
        options.addStretch(1)
        info.box().addLayout(options)
        root.addWidget(info)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(12)
        self.btn_launch = button("启动 Antigravity", "primary")
        self.btn_launch.setMinimumHeight(50)
        self.btn_launch.clicked.connect(self._launch)
        self.btn_kill = button("结束全部进程", "danger")
        self.btn_kill.clicked.connect(self._kill)
        actions_row.addWidget(self.btn_launch, 3)
        actions_row.addWidget(self.btn_kill, 1)
        root.addLayout(actions_row)

        log_card = Card("启动日志")
        self.log = LogView()
        log_card.box().addWidget(self.log)
        root.addWidget(log_card, 1)

    def update_state(self, snap):
        kernel = snap["kernel"]
        port = kernel.get("port") or paths.DEFAULT_PORT
        self.summary.setText(
            "端口 %d　·　节点 %s　·　代理 http://127.0.0.1:%d"
            % (port, pretty(kernel.get("node") or "—"), port)
        )

    def _launch(self):
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)
        extra = ["--disable-quic"] if self.chk_quic.isChecked() else []
        bypass = self.bypass.text().strip() or paths.DEFAULT_BYPASS
        self.btn_launch.setEnabled(False)
        self.btn_launch.setText("启动中…")

        def done(result):
            ok, msg = result
            self.btn_launch.setEnabled(True)
            self.btn_launch.setText("启动 Antigravity")
            self.log.add(("✔ " if ok else "✘ ") + msg)
            self.app.log(msg)
            self.app.refresh()

        self.app.run_task(lambda: actions.launch_antigravity(port, bypass, extra), done)

    def _kill(self):
        answer = QMessageBox.question(
            self, "确认结束进程",
            "将强制结束所有 Antigravity 与 language_server 进程。\n未保存的工作会丢失，确定继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return

        def done(result):
            ok, msg = result
            self.log.add(("✔ " if ok else "✘ ") + msg)
            self.app.log(msg)
            self.app.refresh()

        self.app.run_task(actions.kill_antigravity, done)


class NodesPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._all = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.current = QLabel("当前节点：—")
        bar.addWidget(self.current, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索节点名…")
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search, 1)
        self.btn_reload = button("刷新列表")
        self.btn_reload.clicked.connect(self.reload)
        bar.addWidget(self.btn_reload)
        self.btn_test = button("实测可见项")
        self.btn_test.clicked.connect(self._test_visible)
        bar.addWidget(self.btn_test)
        self.btn_switch = button("切换到选中", "primary")
        self.btn_switch.clicked.connect(self._switch)
        bar.addWidget(self.btn_switch)
        root.addLayout(bar)

        self.table = _table(["节点", "延迟", "地区"], stretch=0)
        self.table.doubleClicked.connect(lambda *_: self._switch())
        root.addWidget(self.table, 1)

        self.hint = QLabel("双击行可切换。地区列在实测后填充（合格=200 不跳 .hk）。")
        self.hint.setObjectName("PageHint")
        root.addWidget(self.hint)

    def reload(self):
        self.btn_reload.setEnabled(False)

        def work():
            members, now = clash_api.group_members("GLOBAL")
            return {"all": members, "now": now}

        def done(data):
            self.btn_reload.setEnabled(True)
            self._all = [n for n in (data.get("all") or []) if _is_node(n)]
            self.current.setText("当前节点：" + pretty(data.get("now") or "—"))
            self._fill(self._all)

        def failed(msg):
            self.btn_reload.setEnabled(True)
            self.app.log("读取节点失败：" + msg)

        self.app.run_task(work, done, failed)

    def _fill(self, names):
        self.table.setRowCount(len(names))
        for r, name in enumerate(names):
            item = _cell(pretty(name))
            item.setData(Qt.UserRole, name)
            item.setToolTip(name)
            self.table.setItem(r, 0, item)
            self.table.setItem(r, 1, _cell("—"))
            self.table.setItem(r, 2, _cell("—"))
        self.hint.setText("共 %d 个节点；「实测可见项」最多检测前 6 个。" % len(names))

    def _filter(self, text):
        text = (text or "").strip().lower()
        names = [n for n in self._all if text in n.lower()] if text else list(self._all)
        self._fill(names)

    def _visible_names(self, limit=6):
        names = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item:
                names.append(item.data(Qt.UserRole) or item.text())
            if len(names) >= limit:
                break
        return names

    def _test_visible(self):
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)
        names = self._visible_names()
        if not names:
            return
        self.btn_test.setEnabled(False)
        self.btn_test.setText("实测中…")

        def work():
            with ThreadPoolExecutor(max_workers=6) as pool:
                return list(pool.map(lambda n: (n, checks.region_test(port, timeout=8)), names))

        def done(results):
            self.btn_test.setEnabled(True)
            self.btn_test.setText("实测可见项")
            row_of = {}
            for r in range(self.table.rowCount()):
                item = self.table.item(r, 0)
                if item:
                    row_of[item.data(Qt.UserRole) or item.text()] = r
            for name, res in results:
                r = row_of.get(name)
                if r is None:
                    continue
                if res["ok"]:
                    label, color = "合格", theme.ACCENT
                elif res["code"] in (301, 302, 303, 307, 308):
                    label, color = "受限", theme.WARN
                else:
                    label, color = "失败", theme.DANGER
                cell = _cell(label)
                cell.setForeground(QColor(color))
                self.table.setItem(r, 2, cell)
            self.app.log("节点实测完成：%d 个" % len(results))

        def failed(msg):
            self.btn_test.setEnabled(True)
            self.btn_test.setText("实测可见项")
            self.app.log("实测失败：" + msg)

        self.app.run_task(work, done, failed)

    def _switch(self):
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        if not item:
            return
        name = item.data(Qt.UserRole) or item.text()

        def done(result):
            ok, msg = result
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.current.setText("当前节点：" + pretty(name))
            self.app.refresh()

        self.app.run_task(lambda: actions.switch_node(name), done)


class SettingsPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._loading = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        port_card = Card("混合端口")
        row = QHBoxLayout()
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(paths.DEFAULT_PORT)
        row.addWidget(self.port, 1)
        self.btn_apply = button("保存并应用", "primary")
        self.btn_apply.clicked.connect(self._apply_port)
        row.addWidget(self.btn_apply)
        port_card.box().addLayout(row)
        tip = QLabel("会同时修改内核、config.yaml、系统代理与环境变量。"
                     "7898–7997 是 Windows 保留段，建议 7998。")
        tip.setObjectName("PageHint")
        tip.setWordWrap(True)
        port_card.box().addWidget(tip)
        root.addWidget(port_card)

        proxy_card = Card("系统代理")
        prow = QHBoxLayout()
        self.chk_proxy = QCheckBox("启用系统代理（WinINET）")
        self.chk_proxy.stateChanged.connect(self._toggle_proxy)
        prow.addWidget(self.chk_proxy)
        prow.addStretch(1)
        proxy_card.box().addLayout(prow)
        root.addWidget(proxy_card)

        env_card = Card("代理环境变量（HKCU\\Environment）")
        self.env_table = _table(["变量", "值"])
        self.env_table.setMinimumHeight(148)
        env_card.box().addWidget(self.env_table)
        self.btn_env = button("重设 8 个变量")
        self.btn_env.clicked.connect(self._reset_env)
        env_card.box().addWidget(self.btn_env)
        root.addWidget(env_card, 1)

    def update_state(self, snap):
        self._loading = True
        kernel = snap["kernel"]
        if kernel.get("port"):
            self.port.setValue(int(kernel["port"]))
        self.chk_proxy.setChecked(bool(snap["sysproxy"]["enable"]))
        env = snap["env"]
        rows = [(n, env.get(n, "")) for n in
                ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")]
        self.env_table.setRowCount(len(rows))
        for r, (name, value) in enumerate(rows):
            self.env_table.setItem(r, 0, _cell(name))
            self.env_table.setItem(r, 1, _cell(value or "（未设置）"))
        self._loading = False

    def _apply_port(self):
        port = int(self.port.value())
        self.app.target_port = port
        self.app.run_task(lambda: actions.repair(port), self._repaired)

    def _repaired(self, result):
        logs, ok = result
        for line in logs:
            self.app.log(line)
        if ok:
            QMessageBox.information(self, "完成", "端口已应用。\n建议到 Clash Verge 设置页确认端口显示一致。")
        else:
            QMessageBox.warning(self, "部分失败", "\n".join(logs))
        self.app.refresh()

    def _toggle_proxy(self, state):
        if self._loading:
            return
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)
        enabled = state == Qt.Checked

        def done(result):
            ok, msg = result
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh()

        self.app.run_task(lambda: actions.set_system_proxy(enabled, port), done)

    def _reset_env(self):
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)

        def done(result):
            ok, msg = result
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh()

        self.app.run_task(lambda: actions.set_env_vars(port), done)


class DiagnosePage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.report = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        bar = QHBoxLayout()
        self.btn_run = button("运行完整诊断（含节点实测）", "primary")
        self.btn_run.clicked.connect(self._run)
        bar.addWidget(self.btn_run)
        self.btn_copy = button("复制报告")
        self.btn_copy.clicked.connect(self._copy)
        bar.addWidget(self.btn_copy)
        bar.addStretch(1)
        root.addLayout(bar)

        card = Card("诊断结果")
        self.table = _table(["项目", "结果", "详情"], stretch=2)
        card.box().addWidget(self.table)
        root.addWidget(card, 1)

    def _run(self):
        self.btn_run.setEnabled(False)
        self.btn_run.setText("诊断中…")

        def work():
            snap = checks.snapshot(deep=True)
            return snap, checks.diagnose_items(snap)

        def done(payload):
            self.btn_run.setEnabled(True)
            self.btn_run.setText("运行完整诊断（含节点实测）")
            snap, items = payload
            self.table.setRowCount(len(items))
            lines = ["Antigravity 代理控制台 · 诊断报告",
                     "时间：" + time.strftime("%Y-%m-%d %H:%M:%S"), ""]
            for r, (name, ok, detail) in enumerate(items):
                self.table.setItem(r, 0, _cell(name))
                cell = _cell("通过" if ok else "异常")
                cell.setForeground(QColor(theme.ACCENT if ok else theme.DANGER))
                self.table.setItem(r, 1, cell)
                self.table.setItem(r, 2, _cell(detail))
                lines.append("[%s] %s：%s" % ("OK" if ok else "!!", name, detail))
            fails = [i for i in snap["issues"] if i["level"] == "fail"]
            lines.append("")
            lines.append("结论：" + ("全部通过" if not fails else "%d 项需要修复" % len(fails)))
            self.report = "\n".join(lines)
            self.app.log("诊断完成：" + ("通过" if not fails else "%d 项异常" % len(fails)))

        def failed(msg):
            self.btn_run.setEnabled(True)
            self.btn_run.setText("运行完整诊断（含节点实测）")
            self.app.log("诊断失败：" + msg)

        self.app.run_task(work, done, failed)

    def _copy(self):
        if not self.report:
            return
        QApplication.clipboard().setText(self.report)
        self.app.log("诊断报告已复制到剪贴板")