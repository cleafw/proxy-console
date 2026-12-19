# -*- coding: utf-8 -*-
"""六个页面：总览 / 目标 / 覆写 / 节点 / 设置 / 诊断。"""
import re
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QFontMetrics
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea, QSizePolicy, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core import actions, browser, checks, clash_api, override, paths, targets
from . import theme
from .widgets import Badge, Card, LogView, StatTile, button

_EMOJI_RE = re.compile("[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")


def pretty(text):
    """去掉国旗/emoji：YaHei 不含彩色 emoji，国旗会退化成 sg / jp 字母。"""
    cleaned = _EMOJI_RE.sub("", str(text or "")).strip()
    return cleaned or str(text or "").strip()


_NOT_NODE = {"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL"}
_NOT_NODE_HINTS = ("到期时间", "已用：", "剩余", "套餐", "流量", "官网")


def _is_node(name, selector_names=()):
    """过滤 GLOBAL 组里混入的策略组、内置策略与订阅信息行。"""
    if name in _NOT_NODE or name in selector_names:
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


def _reserve_label_height(label):
    """按当前宽度预留下方说明行高度，避免 wordWrap 的 sizeHint 偏低被挤叠。"""
    if label is None:
        return
    width = max(label.width(), label.sizeHint().width(), 160)
    needed = label.heightForWidth(width)
    if needed < 1:
        needed = label.sizeHint().height()
    label.setMinimumHeight(max(int(needed), 32))


def _fit_table_height(table, max_height=None):
    """按表头+行高设定表格高度；超出 max 则表内滚动。须在 tip 已占位、页面可滚动时使用。"""
    table.resizeRowsToContents()
    header = table.horizontalHeader()
    hh = header.height()
    if hh <= 0:
        hh = max(header.sizeHint().height(), 28)
    rows = table.rowCount()
    rh = (
        sum(table.rowHeight(r) for r in range(rows))
        if rows
        else table.verticalHeader().defaultSectionSize()
    )
    h = hh + rh + (table.frameWidth() * 2) + 2
    if max_height is not None and h > int(max_height):
        table.setFixedHeight(int(max_height))
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    else:
        table.setFixedHeight(max(h, 72))
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)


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


def _wrap_check(text, checked=False):
    """勾选框 + 可换行标签（PyQt5 QCheckBox 无 setWordWrap）。"""
    host = QWidget()
    host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
    host.setMinimumHeight(32)
    lay = QHBoxLayout(host)
    lay.setContentsMargins(0, 4, 0, 4)
    lay.setSpacing(10)
    chk = QCheckBox()
    chk.setChecked(bool(checked))
    chk.setFixedSize(22, 22)
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    lbl.setMinimumWidth(140)
    lbl.setMinimumHeight(28)
    lbl.setCursor(Qt.PointingHandCursor)

    def _toggle_from_label(_event):
        chk.toggle()

    lbl.mousePressEvent = _toggle_from_label
    lay.addWidget(chk, 0, Qt.AlignTop)
    lay.addWidget(lbl, 1)
    host.isChecked = chk.isChecked
    host.setChecked = chk.setChecked
    host.stateChanged = chk.stateChanged
    host._chk = chk
    host._label = lbl
    return host


def _probe_status_cell(ok, detail=""):
    """节点多目标列：绿通 / 红不通 / 灰未测。"""
    if ok is None:
        cell = _cell("—")
        cell.setForeground(QColor(theme.MUTED))
        cell.setToolTip(detail or "尚未实测")
    elif ok:
        cell = _cell("● 通")
        cell.setForeground(QColor(theme.ACCENT))
        cell.setToolTip(detail or "连通正常")
    else:
        cell = _cell("● 不通")
        cell.setForeground(QColor(theme.DANGER))
        cell.setToolTip(detail or "探测失败")
    return cell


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
        "浏览器 / 桌面应用",
        "大多数桌面软件走系统代理，同时遵循你设置的代理绕过列表（ProxyOverride）。",
    ),
    # 环境变量行由 checks.env_port_role(procs) 按检测到的客户端动态覆盖
    "环境变量 HTTP_PROXY": (
        "命令行 / AI 客户端",
        "CLI 与读环境变量的 AI 客户端。这里指错会报网络错误。",
    ),
}


class TargetsPage(QWidget):
    """多 AI 目标：地区完整性 / Codex / ChatGPT / Claude —— 测网络、应用/移除规则。"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._state = targets.load_services_state()
        self._last_probe = None
        self._cards = {}

        # 整页滚动：四卡内容+三按钮高度固定，禁止再被压进叠字
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 8, 0)
        root.setSpacing(12)

        top = Card("出口与批量操作")
        self.lbl_exit = QLabel("出口 IP：尚未探测（点「测试全部」）")
        self.lbl_exit.setObjectName("PageHint")
        self.lbl_exit.setWordWrap(True)
        top.box().addWidget(self.lbl_exit)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_probe_all = button("测试全部目标", "primary")
        self.btn_probe_all.clicked.connect(self._probe_all)
        row.addWidget(self.btn_probe_all)
        self.btn_apply_enabled = button("应用已启用目标规则")
        self.btn_apply_enabled.clicked.connect(self._apply_enabled)
        row.addWidget(self.btn_apply_enabled)
        self.btn_rollback = button("回滚上次覆写")
        self.btn_rollback.clicked.connect(self._rollback)
        row.addWidget(self.btn_rollback)
        row.addStretch(1)
        top.box().addLayout(row)
        tip = QLabel(
            "「地区完整性」对应 Gemini / Antigravity / Google；其余目标复用同一套 Clash 强制代理覆写。"
            "「应用」会合并已启用目标的域名规则并热重载内核；「移除」只关掉该目标预设。"
        )
        tip.setObjectName("PageHint")
        tip.setWordWrap(True)
        top.box().addWidget(tip)
        root.addWidget(top)

        # 2×2：避免四列挤窄导致右卡裁切、按钮竖向互压
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, svc in enumerate(targets.SERVICES):
            card = self._build_service_card(svc)
            self._cards[svc["id"]] = card
            grid.addWidget(card["widget"], i // 2, i % 2)
        root.addLayout(grid)

        log_card = Card("目标操作日志")
        self.log = LogView()
        self.log.setMinimumHeight(120)
        log_card.box().addWidget(self.log)
        root.addWidget(log_card)
        root.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll)
        self._refresh_checks()

    def _build_service_card(self, svc):
        frame = Card(svc["title"])
        frame.setMinimumWidth(0)
        frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        frame.box().setSpacing(10)
        sub = QLabel(svc["subtitle"])
        sub.setObjectName("PageHint")
        sub.setWordWrap(True)
        frame.box().addWidget(sub)
        desc = QLabel(svc["desc"])
        desc.setObjectName("TileSub")
        desc.setWordWrap(True)
        frame.box().addWidget(desc)

        chk = _wrap_check(
            "启用强制代理规则",
            bool((self._state.get(svc["id"]) or {}).get("enabled")),
        )
        chk.setMinimumWidth(0)
        chk._label.setMinimumWidth(80)
        chk.stateChanged.connect(lambda _v, sid=svc["id"]: self._on_toggle(sid))
        frame.box().addWidget(chk)

        # 状态与详情分行，避免 pill 与长 URL 重叠
        badge = Badge("尚未测试", "info")
        badge.setMaximumWidth(10000)
        frame.box().addWidget(badge)
        detail = QLabel("点击「测试」查看连通性与地区结果。")
        detail.setObjectName("PageHint")
        detail.setWordWrap(True)
        detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        detail.setMinimumHeight(28)
        detail.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        frame.box().addWidget(detail)
        cover = QLabel("规则覆盖：—")
        cover.setObjectName("PageHint")
        cover.setWordWrap(True)
        frame.box().addWidget(cover)

        # 按钮固定高度、无 stretch 抢位，三钮间距明确，禁止互压
        btn_col = QVBoxLayout()
        btn_col.setSpacing(8)
        btn_col.setContentsMargins(0, 4, 0, 0)
        btn_test = button("测试", "ghost")
        btn_test.setToolTip("测试网络连通性与地区")
        btn_test.clicked.connect(lambda _=False, sid=svc["id"]: self._probe_one(sid))
        btn_apply = button("应用规则", "primary")
        btn_apply.clicked.connect(lambda _=False, sid=svc["id"]: self._apply_one(sid))
        btn_remove = button("移除规则", "ghost")
        btn_remove.setToolTip("移除此目标的强制代理规则")
        btn_remove.clicked.connect(lambda _=False, sid=svc["id"]: self._remove_one(sid))
        for btn in (btn_test, btn_apply, btn_remove):
            btn.setMinimumHeight(34)
            btn.setMaximumHeight(36)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn_col.addWidget(btn)
        frame.box().addLayout(btn_col)
        return {
            "widget": frame,
            "chk": chk,
            "badge": badge,
            "detail": detail,
            "cover": cover,
            "btn_test": btn_test,
            "btn_apply": btn_apply,
            "btn_remove": btn_remove,
        }

    @staticmethod
    def _set_detail_text(label, text):
        raw = text or "—"
        label.setToolTip(raw)
        # 过长 URL 在卡内省略中间，完整内容放 tooltip
        metrics = QFontMetrics(label.font())
        width = max(120, label.width() - 8) if label.width() > 40 else 200
        if len(raw) > 80 or "://" in raw:
            label.setText(metrics.elidedText(raw, Qt.ElideMiddle, width))
        else:
            label.setText(raw)

    def _on_toggle(self, service_id):
        card = self._cards.get(service_id)
        if not card:
            return
        self._state.setdefault(service_id, {})["enabled"] = card["chk"].isChecked()
        targets.save_services_state(self._state)

    def _refresh_checks(self):
        try:
            cov = targets.coverage_report()
        except Exception:
            cov = {}
        for sid, card in self._cards.items():
            info = cov.get(sid) or {}
            card["cover"].setText(
                "规则覆盖：%s/%s%s"
                % (
                    info.get("matched", 0),
                    info.get("total", 0),
                    " · 已完整" if info.get("complete") else "",
                )
            )
            enabled = bool((self._state.get(sid) or {}).get("enabled"))
            if card["chk"].isChecked() != enabled:
                card["chk"].blockSignals(True)
                card["chk"].setChecked(enabled)
                card["chk"].blockSignals(False)

    def update_state(self, snap):
        self._state = targets.load_services_state()
        self._refresh_checks()
        # 若总览深度检查带了地区完整性结果，同步到对应卡
        region = snap.get("region")
        if region is not None and "integrity" in self._cards:
            card = self._cards["integrity"]
            if region.get("ok"):
                card["badge"].setText("地区合格")
                card["badge"].set_level("ok")
            else:
                card["badge"].setText("地区异常")
                card["badge"].set_level("bad")
            self._set_detail_text(card["detail"], region.get("detail") or "—")

    def _port(self):
        return int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)

    def _set_busy(self, busy):
        for card in self._cards.values():
            for key in ("btn_test", "btn_apply", "btn_remove", "chk"):
                card[key].setEnabled(not busy)
        self.btn_probe_all.setEnabled(not busy)
        self.btn_apply_enabled.setEnabled(not busy)
        self.btn_rollback.setEnabled(not busy)

    def _apply_probe_result(self, payload):
        self._last_probe = payload
        exit_info = payload.get("exit") or {}
        if exit_info.get("raw_ok"):
            self.lbl_exit.setText(
                "出口 IP：%s　·　%s %s %s　·　%s"
                % (
                    exit_info.get("ip") or "—",
                    exit_info.get("country") or "",
                    exit_info.get("region") or "",
                    exit_info.get("city") or "",
                    exit_info.get("org") or "",
                )
            )
        elif exit_info:
            self.lbl_exit.setText("出口 IP：探测失败（%s）" % (exit_info.get("err") or "无数据"))

        services = payload.get("services") or {}
        if payload.get("id") and payload.get("title"):
            # 单目标结果
            services = {payload["id"]: payload}
        for sid, res in services.items():
            card = self._cards.get(sid)
            if not card:
                continue
            if res.get("ok"):
                card["badge"].setText("连通正常")
                card["badge"].set_level("ok")
            else:
                card["badge"].setText("探测异常")
                card["badge"].set_level("bad")
            self._set_detail_text(card["detail"], res.get("detail") or "—")
        self._refresh_checks()

    def refresh_theme(self):
        for card in self._cards.values():
            card["badge"].refresh_theme()

    def _probe_all(self):
        port = self._port()
        self._set_busy(True)
        self.btn_probe_all.setText("测试中…")
        self.log.add("开始测试全部目标（经 127.0.0.1:%d）…" % port)

        def done(payload):
            self._set_busy(False)
            self.btn_probe_all.setText("测试全部目标")
            self._apply_probe_result(payload)
            ok_n = sum(1 for s in (payload.get("services") or {}).values() if s.get("ok"))
            self.log.add("全部测试完成：%d/%d 目标正常" % (ok_n, len(targets.SERVICES)))
            self.app.log("目标页：全部测试完成 %d/%d" % (ok_n, len(targets.SERVICES)))

        self.app.run_task(lambda: targets.probe_all(port, with_exit_ip=True), done)

    def _probe_one(self, service_id):
        port = self._port()
        self._set_busy(True)
        title = (targets.get_service(service_id) or {}).get("title") or service_id
        self.log.add("测试 %s…" % title)

        def work():
            res = targets.probe_service(port, service_id)
            exit_info = targets.probe_exit_ip(port)
            return {"services": {service_id: res}, "exit": exit_info, "id": service_id}

        def done(payload):
            self._set_busy(False)
            self._apply_probe_result(payload)
            res = (payload.get("services") or {}).get(service_id) or {}
            self.log.add(("%s：%s — %s" % (title, "OK" if res.get("ok") else "FAIL", res.get("detail") or "")))
            self.app.log("目标探测 %s：%s" % (title, res.get("detail") or ""))

        self.app.run_task(work, done)

    def _apply_one(self, service_id):
        title = (targets.get_service(service_id) or {}).get("title") or service_id
        self._set_busy(True)
        self.log.add("应用 %s 规则…" % title)

        def done(result):
            ok, logs = result
            self._set_busy(False)
            for line in logs:
                self.log.add(line)
            self._state = targets.load_services_state()
            self._refresh_checks()
            if ok:
                QMessageBox.information(self, "已应用", "%s 规则已写入并热重载。\n可在「覆写」页查看完整列表。" % title)
            else:
                QMessageBox.warning(self, "应用失败", "\n".join(logs))
            self.app.refresh(deep=False)

        self.app.run_task(lambda: targets.enable_and_apply(service_id), done)

    def _remove_one(self, service_id):
        title = (targets.get_service(service_id) or {}).get("title") or service_id
        answer = QMessageBox.question(
            self, "移除目标规则",
            "将关闭「%s」并从强制代理规则中移除其预设域名，确定？" % title,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True)

        def done(result):
            ok, logs = result
            self._set_busy(False)
            for line in logs:
                self.log.add(line)
            self._state = targets.load_services_state()
            self._refresh_checks()
            self.app.refresh(deep=False)
            if not ok:
                QMessageBox.warning(self, "移除失败", "\n".join(logs))

        self.app.run_task(lambda: targets.disable_and_apply(service_id), done)

    def _apply_enabled(self):
        # 先同步勾选框状态
        for sid, card in self._cards.items():
            self._state.setdefault(sid, {})["enabled"] = card["chk"].isChecked()
        self._set_busy(True)
        self.log.add("应用全部已启用目标规则…")

        def done(result):
            ok, logs = result
            self._set_busy(False)
            for line in logs:
                self.log.add(line)
            self._state = targets.load_services_state()
            self._refresh_checks()
            self.app.refresh(deep=False)
            if ok:
                QMessageBox.information(self, "已应用", "\n".join(logs))
            else:
                QMessageBox.warning(self, "部分失败", "\n".join(logs))

        state = dict(self._state)
        self.app.run_task(lambda: targets.apply_enabled_targets(state), done)

    def _rollback(self):
        answer = QMessageBox.question(
            self, "回滚覆写",
            "将恢复最近一次 config.json.bak.GUI-* 备份并重新热重载内核。确定？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True)

        def done(result):
            ok, logs = result
            self._set_busy(False)
            for line in logs:
                self.log.add(line)
            self._state = targets.load_services_state()
            self._refresh_checks()
            self.app.refresh(deep=True)
            if ok:
                QMessageBox.information(self, "已回滚", "\n".join(logs))
            else:
                QMessageBox.warning(self, "回滚失败", "\n".join(logs))

        self.app.run_task(targets.rollback_last_override, done)


class OverviewPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        # 整页可滚动：端口表按内容增高 + tip 独立占位时，不再被窗口高度挤进叠字
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 8, 0)
        root.setSpacing(12)

        # 1) Chrome 提示条（按需显示）
        self.chrome_bar = QFrame()
        self.chrome_bar.setObjectName("ChromeBar")
        self.chrome_bar.setVisible(False)
        cbl = QHBoxLayout(self.chrome_bar)
        cbl.setContentsMargins(14, 10, 14, 10)
        cbl.setSpacing(10)
        chrome_left = QVBoxLayout()
        chrome_left.setSpacing(2)
        self.chrome_title = QLabel("")
        self.chrome_title.setObjectName("ChromeBarTitle")
        self.chrome_title.setWordWrap(True)
        self.chrome_link = QLabel("")
        self.chrome_link.setObjectName("ChromeBarLink")
        self.chrome_link.setOpenExternalLinks(True)
        self.chrome_link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.chrome_link.setVisible(False)
        chrome_left.addWidget(self.chrome_title)
        chrome_left.addWidget(self.chrome_link)
        cbl.addLayout(chrome_left, 1)
        root.addWidget(self.chrome_bar)

        # 2) 告警 / 操作横幅
        self.banner = QFrame()
        self.banner.setObjectName("BannerOk")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(4)
        self.banner_title = QLabel("正在读取状态…")
        self.banner_title.setObjectName("BannerTitle")
        self.banner_title.setWordWrap(True)
        self.banner_sub = QLabel("")
        self.banner_sub.setObjectName("BannerSub")
        self.banner_sub.setWordWrap(True)
        self.banner_sub.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.banner_title)
        left.addWidget(self.banner_sub)
        bl.addLayout(left, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(6)
        btn_col.setAlignment(Qt.AlignTop)
        self.btn_mode = button("切到规则模式")
        self.btn_mode.setMinimumWidth(148)
        self.btn_mode.clicked.connect(self._toggle_mode)
        btn_col.addWidget(self.btn_mode)

        self.btn_find_valid = button("测合格并切换", "primary")
        self.btn_find_valid.setMinimumWidth(148)
        self.btn_find_valid.clicked.connect(self._find_valid)
        self.btn_find_valid.setVisible(False)
        btn_col.addWidget(self.btn_find_valid)

        self.btn_repair = button("一键修复", "primary")
        self.btn_repair.setMinimumWidth(148)
        self.btn_repair.clicked.connect(self._repair)
        btn_col.addWidget(self.btn_repair)
        bl.addLayout(btn_col)
        root.addWidget(self.banner)

        # 3) 状态卡网格
        grid = QHBoxLayout()
        grid.setSpacing(12)
        grid.setContentsMargins(0, 0, 0, 0)
        self.tile_port = StatTile("Clash 端口与模式", "—")
        self.tile_node = StatTile("生效出口节点", "—")
        self.tile_proxy = StatTile("系统代理", "—")
        self.tile_proc = StatTile("目标程序", "—")
        for tile in (self.tile_port, self.tile_node, self.tile_proxy, self.tile_proc):
            tile.setMinimumHeight(108)
            tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            grid.addWidget(tile, 1)
        root.addLayout(grid)

        # 4) 端口一致性 + 当前问题
        # 表格 Fixed 随内容；tip 在表格外 stretch=0；页面滚动消化总高度，禁止再叠字
        body = QHBoxLayout()
        body.setSpacing(12)
        body.setContentsMargins(0, 0, 0, 0)
        port_card = Card("端口一致性（四路对比）")
        port_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.port_table = _table(["来源", "端口", "状态", "作用 / 谁在读"], stretch=3)
        self.port_table.setWordWrap(True)
        self.port_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.port_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        port_card.box().addWidget(self.port_table, 0)
        self.port_tip = QLabel(
            "四路端口一致 + 全局扩展覆写生效后，国内可直连；Gemini / Antigravity 还需顶栏「地区完整性」为绿才算可用。"
        )
        self.port_tip.setObjectName("PageHint")
        self.port_tip.setWordWrap(True)
        self.port_tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        _reserve_label_height(self.port_tip)
        port_card.box().addSpacing(4)
        port_card.box().addWidget(self.port_tip, 0)
        body.addWidget(port_card, 3)

        issue_card = Card("当前问题")
        issue_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.issue_table = _table(["级别", "说明与建议"], stretch=1)
        self.issue_table.setWordWrap(True)
        self.issue_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.issue_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        issue_card.box().addWidget(self.issue_table, 0)
        body.addWidget(issue_card, 2)
        root.addLayout(body, 0)

        # 5) 结束进程区（总览最末尾；仅主进程确认在跑时显示对应按钮）
        self.kill_card = Card("结束进程")
        self.kill_hint = QLabel(
            "仅在检测到对应客户端主进程时显示结束按钮；强制结束会丢失未保存工作。"
        )
        self.kill_hint.setObjectName("PageHint")
        self.kill_hint.setWordWrap(True)
        self.kill_card.box().addWidget(self.kill_hint)
        proc_row = QHBoxLayout()
        proc_row.setContentsMargins(0, 2, 0, 0)
        proc_row.setSpacing(8)
        self.kill_btns = {}
        for meta in checks.AI_CLIENTS:
            mains = meta.get("main_images") or meta.get("images") or ()
            btn = button("结束 %s 进程" % meta["title"], "danger")
            btn.setVisible(False)
            btn.setMinimumWidth(132)
            btn.setToolTip(
                "强制结束 %s 主进程（%s）。未保存工作会丢失，操作前请确认。"
                % (meta["title"], "、".join(mains))
            )
            btn.clicked.connect(
                lambda _checked=False, cid=meta["id"]: self._kill_ai_client(cid)
            )
            self.kill_btns[meta["id"]] = btn
            proc_row.addWidget(btn)
        proc_row.addStretch(1)
        self.kill_empty = QLabel("当前未检测到可结束的 AI 客户端主进程。")
        self.kill_empty.setObjectName("PageHint")
        proc_row.addWidget(self.kill_empty)
        self.kill_card.box().addLayout(proc_row)
        root.addWidget(self.kill_card)
        root.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def _toggle_mode(self):
        cur = (self.app.snap.get("kernel", {}).get("mode") or "rule").lower()
        target_mode = "global" if cur == "rule" else "rule"
        self.btn_mode.setEnabled(False)

        def done(result):
            ok, msg = result
            self.btn_mode.setEnabled(True)
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh(deep=True)

        self.app.run_task(lambda: actions.set_clash_mode(target_mode), done)

    def _repair(self):
        port = int(getattr(self.app, "target_port", paths.DEFAULT_PORT))
        self.btn_repair.setEnabled(False)
        self.btn_repair.setText("修复中…")

        def work():
            return actions.repair(port)

        def done(result):
            logs, ok = result
            self.btn_repair.setEnabled(True)
            self.btn_repair.setText("一键修复")
            for line in logs:
                self.app.log(line)
            self.app.refresh(deep=True)
            if not ok:
                QMessageBox.warning(self, "部分失败", "\n".join(logs))

        self.app.run_task(work, done)

    def _find_valid(self):
        if hasattr(self.app, "goto_nodes_and_find"):
            self.app.goto_nodes_and_find()

    @staticmethod
    def _is_node_region_fail(issue):
        layer = (issue.get("layer") or "")
        return layer in ("节点", "Gemini 锁区", "地区完整性")

    def _kill_ai_client(self, client_id):
        meta = checks.get_ai_client(client_id)
        if not meta:
            self.app.log("✘ 未知客户端：" + str(client_id))
            return
        mains = meta.get("main_images") or meta.get("images") or ()
        images = meta.get("images") or mains
        detail = "、".join(images)
        if set(images) != set(mains):
            detail = "主进程 %s；一并结束 %s" % (
                "、".join(mains), "、".join(images),
            )
        answer = QMessageBox.question(
            self, "确认结束进程",
            "将强制结束「%s」相关进程：\n%s\n\n"
            "此操作不可撤销，未保存的工作会丢失。确定继续？"
            % (meta["title"], detail),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return

        def done(result):
            ok, msg = result
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh()

        self.app.run_task(lambda: actions.kill_ai_client(client_id), done)

    def _refresh_chrome_bar(self, chrome_info=None):
        info = chrome_info or browser.detect()
        status = info.get("status")
        if status == "running":
            self.chrome_bar.setVisible(False)
            return info
        self.chrome_bar.setVisible(True)
        self.chrome_title.setText(info.get("message") or "")
        if status == "not_installed":
            url = paths.CHROME_DOWNLOAD_URL
            self.chrome_link.setText(
                '<a href="%s">打开 GitHub 下载 Chromium（Windows）</a>' % url
            )
            self.chrome_link.setVisible(True)
        else:
            self.chrome_link.clear()
            self.chrome_link.setVisible(False)
        return info

    def update_state(self, snap):
        self._refresh_chrome_bar(snap.get("chrome"))
        kernel = snap["kernel"]
        ov = snap.get("override") or {}
        issues = snap["issues"]
        fails = [i for i in issues if i["level"] == "fail"]
        warns = [i for i in issues if i["level"] == "warn"]

        cur_mode = (kernel.get("mode") or "rule").lower()
        self.btn_mode.setVisible(bool(kernel.get("ok")))
        self.btn_mode.setText("切到全局模式" if cur_mode == "rule" else "切到规则模式（推荐）")

        node_fails = [i for i in fails if self._is_node_region_fail(i)]
        # 锁区/节点问题时主推「测合格并切换」；端口类仍用「一键修复」
        self.btn_find_valid.setVisible(bool(node_fails))
        if node_fails:
            self.btn_repair.setObjectName("GhostBtn")
            self.btn_find_valid.setObjectName("PrimaryBtn")
        else:
            self.btn_repair.setObjectName("PrimaryBtn")
            self.btn_find_valid.setObjectName("GhostBtn")
        for btn in (self.btn_repair, self.btn_find_valid):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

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
            mode_cn = "规则模式（国内直连 + 强制规则走代理）" if cur_mode == "rule" else "全局模式"
            title = "链路就绪 · " + mode_cn
            sub = "四路端口一致，%d 条强制代理规则已在内核生效" % ov.get("active_rules", 0)
        self.banner.setObjectName(style)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner_title.setText(title)
        self.banner_sub.setText(sub)

        rule_stat = "覆写 %d/%d" % (ov.get("active_rules", 0), ov.get("total_rules", 0))
        self.tile_port.set(
            kernel.get("port") or "—",
            "%s · %s · ipv6 %s" % (
                "规则模式" if cur_mode == "rule" else (cur_mode or "—"),
                rule_stat,
                "开(风险)" if kernel.get("ipv6") else "关",
            ),
        )
        grp = pretty(kernel.get("group") or "GLOBAL")
        self.tile_node.set(
            pretty(kernel.get("node") or "—"),
            "分组 %s · 可在「节点」页实测切换" % grp,
        )
        sysproxy = snap["sysproxy"]
        bypass_cnt = len([x for x in (sysproxy.get("override") or "").split(";") if x.strip()])
        self.tile_proxy.set(
            "开" if sysproxy["enable"] else "关",
            "%s · 绕过 %d 项" % (sysproxy["server"] or "未设置", bypass_cnt),
        )
        procs = snap.get("procs") or {}
        running = checks.running_ai_clients(procs)
        total = int(procs.get("total") or sum(c["count"] for c in running) or 0)
        if running:
            parts = []
            for c in running:
                detail_bits = [
                    "%s %d" % (img.replace(".exe", ""), n)
                    for img, n in (c.get("by_image") or {}).items()
                    if n and img.lower() != (c["title"] + ".exe").lower()
                ]
                if detail_bits:
                    parts.append("%s %d（%s）" % (c["title"], c["count"], "、".join(detail_bits)))
                else:
                    parts.append("%s %d" % (c["title"], c["count"]))
            self.tile_proc.set(total, " · ".join(parts))
        else:
            self.tile_proc.set(0, "未检测到已知 AI 客户端")
        any_kill = False
        for cid, btn in self.kill_btns.items():
            show = any(c["id"] == cid for c in running)
            btn.setVisible(show)
            any_kill = any_kill or show
        self.kill_empty.setVisible(not any_kill)

        region = snap.get("region")
        if region is not None and region.get("ok") is False:
            self.port_tip.setText(
                "四路端口与覆写是分流基础；当前出口未通过地区完整性实测，"
                "Gemini / Antigravity 仍不可用——请到「节点」页换合格出口。"
            )
        elif region is not None and region.get("ok") is True:
            self.port_tip.setText(
                "四路端口一致 + 全局扩展覆写生效，即可在「规则模式」下国内直连；"
                "地区完整性已通过，Gemini / Antigravity 可经代理使用。"
            )
        else:
            self.port_tip.setText(
                "四路端口一致 + 全局扩展覆写生效后，国内可直连；"
                "Gemini / Antigravity 还需顶栏「地区完整性」为绿才算可用。"
            )

        target = kernel.get("port") or paths.DEFAULT_PORT
        env_port = _env_port(snap["env"].get("HTTP_PROXY"))
        rows = [
            ("内核 /configs", kernel.get("port"), kernel["ok"]),
            ("config.yaml", snap["config"].get("port"), snap["config"].get("exists")),
            ("系统代理 WinINET", sysproxy["port"], sysproxy["enable"]),
            ("环境变量 HTTP_PROXY", env_port, bool(env_port)),
        ]
        self.port_table.setRowCount(len(rows))
        env_role, env_detail = checks.env_port_role(procs)
        for r, (name, port, ok) in enumerate(rows):
            if name == "环境变量 HTTP_PROXY":
                role, detail = env_role, env_detail
            else:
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
        _fit_table_height(self.port_table)
        _reserve_label_height(self.port_tip)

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
            tip = (issue.get("tip") or "").strip()
            item.setToolTip(("%s\n%s" % (text, tip)).strip() if tip else text)
            self.issue_table.setItem(r, 1, item)
        _fit_table_height(self.issue_table, max_height=320)
        QTimer.singleShot(0, self._refit_overview_tables)

    def _refit_overview_tables(self):
        if not hasattr(self, "port_table"):
            return
        _fit_table_height(self.port_table)
        _fit_table_height(self.issue_table, max_height=320)
        _reserve_label_height(self.port_tip)
        # 高度变化后立刻重排，避免 tip 仍停在旧 Y 而与表格矩形短暂重叠
        for w in (self.port_table, self.issue_table, self.port_tip):
            w.updateGeometry()
        card = self.port_table.parentWidget()
        if card is not None and card.layout() is not None:
            card.layout().activate()
            card.adjustSize()
        self.updateGeometry()

    def refresh_theme(self):
        pass


class OverridePage(QWidget):
    """全局扩展覆写配置页：管理强制走代理域名、全局选项及规则模式热重载。"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._dirty = False
        self._loading_ui = False

        # 整页可滚动，避免右栏长文案把窗口撑出可视区后被裁切
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        page_scroll = QScrollArea()
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.NoFrame)
        page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 8, 0)
        root.setSpacing(12)

        # 顶部运行模式与生效状态条
        top_card = Card("运行模式与内核覆写状态")
        trow = QHBoxLayout()
        trow.setSpacing(10)
        self.badge_rules = Badge("检测中…", "info")
        self.badge_files = Badge("文件检测中…", "info")
        self.lbl_target = QLabel("当前生效分组：—")
        self.lbl_target.setObjectName("PageHint")
        self.lbl_target.setWordWrap(True)
        trow.addWidget(self.badge_rules)
        trow.addWidget(self.badge_files)
        trow.addWidget(self.lbl_target, 1)
        top_card.box().addLayout(trow)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        self.btn_rule_mode = button("规则模式（推荐：国内直连）")
        self.btn_rule_mode.clicked.connect(lambda: self._set_mode("rule"))
        self.btn_global_mode = button("全局模式")
        self.btn_global_mode.clicked.connect(lambda: self._set_mode("global"))
        mode_row.addWidget(self.btn_rule_mode)
        mode_row.addWidget(self.btn_global_mode)
        mode_row.addStretch(1)
        top_card.box().addLayout(mode_row)
        root.addWidget(top_card)

        # 中部左右分栏：左规则 / 右选项；右栏可收缩换行，禁止横向撑破窗口
        mid = QHBoxLayout()
        mid.setSpacing(12)

        rules_card = Card("始终走代理的前置规则")
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.inp_domain = QLineEdit()
        self.inp_domain.setPlaceholderText("域名或规则，如 gemini.google.com / claude.ai")
        self.inp_domain.returnPressed.connect(self._add_domain)
        add_row.addWidget(self.inp_domain, 1)
        self.btn_add = button("+ 添加")
        self.btn_add.clicked.connect(self._add_domain)
        add_row.addWidget(self.btn_add)
        rules_card.box().addLayout(add_row)

        tool_row = QHBoxLayout()
        tool_row.setSpacing(8)
        self.btn_defaults = button("恢复 Gemini / Google 默认规则")
        self.btn_defaults.clicked.connect(self._restore_defaults)
        self.btn_from_targets = button("按「目标」已启用项填充")
        self.btn_from_targets.clicked.connect(self._fill_from_targets)
        tool_row.addWidget(self.btn_defaults)
        tool_row.addWidget(self.btn_from_targets)
        tool_row.addStretch(1)
        rules_card.box().addLayout(tool_row)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("RuleEditor")
        self.editor.setMinimumHeight(220)
        self.editor.textChanged.connect(self._mark_dirty)
        rules_card.box().addWidget(self.editor, 1)

        rule_tip = QLabel(
            "每行一条：可写域名（自动转 DOMAIN-SUFFIX）或 DOMAIN / DOMAIN-KEYWORD / IP-CIDR。"
            "强制直连可写 DOMAIN-SUFFIX,example.com,DIRECT。优先级高于订阅直连规则。"
        )
        rule_tip.setObjectName("PageHint")
        rule_tip.setWordWrap(True)
        rules_card.box().addWidget(rule_tip)
        rules_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        mid.addWidget(rules_card, 5)

        opt_card = Card("全局扩展覆写选项")
        opt_card.setMinimumWidth(0)
        opt_card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.chk_enabled = _wrap_check("启用强制代理前置规则", True)
        opt_card.box().addWidget(self.chk_enabled)

        opt_card.box().addSpacing(4)
        lbl_pol = QLabel("强制规则指向的代理策略组：")
        lbl_pol.setObjectName("PageHint")
        lbl_pol.setWordWrap(True)
        opt_card.box().addWidget(lbl_pol)
        self.cmb_policy = QComboBox()
        self.cmb_policy.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cmb_policy.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_policy.setMinimumContentsLength(6)
        self.cmb_policy.setMinimumWidth(0)
        self.cmb_policy.addItem("自动匹配订阅主代理组（推荐）", "AUTO")
        self.cmb_policy.setItemData(
            0,
            "自动匹配当前订阅主代理组（推荐，跨订阅通用）",
            Qt.ToolTipRole,
        )
        opt_card.box().addWidget(self.cmb_policy)

        opt_card.box().addSpacing(6)
        self.chk_ipv6 = _wrap_check("强制关闭 IPv6（防直连暴露 CN）", True)
        self.chk_store = _wrap_check("记忆节点选择（store-selected）", True)
        self.chk_hosts = _wrap_check("禁用系统 Hosts（防 DNS 污染）", True)
        for chk in (self.chk_enabled, self.chk_ipv6, self.chk_store, self.chk_hosts):
            chk.stateChanged.connect(lambda *_: self._mark_dirty())
            chk.setMinimumWidth(0)
            chk._label.setMinimumWidth(80)
        for chk in (self.chk_ipv6, self.chk_store, self.chk_hosts):
            opt_card.box().addWidget(chk)
        self.cmb_policy.currentIndexChanged.connect(lambda *_: self._mark_dirty())

        opt_card.box().addSpacing(6)
        explain = QLabel(
            "工作原理：\n"
            "1. 清理旧 Merge.yaml 里 Clash Verge 2.5+ 已失效的 prepend-rules；\n"
            "2. 同步写入全局 Merge.yaml 与 Script.js，换订阅也不丢；\n"
            "3. 保存后热重载内核，不改系统代理绕过设置。"
        )
        explain.setObjectName("PageHint")
        explain.setWordWrap(True)
        opt_card.box().addWidget(explain)
        opt_card.box().addStretch(1)

        self.btn_save = button("保存覆写并立即重载内核", "primary")
        self.btn_save.setMinimumHeight(44)
        self.btn_save.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.btn_save.clicked.connect(self._save_and_apply)
        opt_card.box().addWidget(self.btn_save)

        opt_scroll = QScrollArea()
        opt_scroll.setWidgetResizable(True)
        opt_scroll.setFrameShape(QFrame.NoFrame)
        opt_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        opt_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        opt_scroll.setMinimumWidth(240)
        opt_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        opt_scroll.setWidget(opt_card)
        mid.addWidget(opt_scroll, 4)

        root.addLayout(mid, 1)
        page_scroll.setWidget(inner)
        outer.addWidget(page_scroll)
        self.reload_from_disk(force=True)

    def _mark_dirty(self):
        if not self._loading_ui:
            self._dirty = True

    def reload_from_disk(self, force=False):
        if self._dirty and not force:
            return
        self._loading_ui = True
        cfg = override.load_override_settings()
        self.chk_enabled.setChecked(bool(cfg.get("enabled", True)))
        self.chk_ipv6.setChecked(bool(cfg.get("forceIpv6Off", True)))
        self.chk_store.setChecked(bool(cfg.get("storeSelected", True)))
        self.chk_hosts.setChecked(bool(cfg.get("disableSystemHosts", True)))
        self.editor.setPlainText("\n".join(cfg.get("rules") or []))
        self._select_policy_combo(cfg.get("targetPolicy") or "AUTO")
        self._dirty = False
        self._loading_ui = False

    def _select_policy_combo(self, policy):
        for i in range(self.cmb_policy.count()):
            if self.cmb_policy.itemData(i) == policy:
                self.cmb_policy.setCurrentIndex(i)
                return
        if policy and policy != "AUTO":
            self.cmb_policy.addItem("指定分组：%s" % policy, policy)
            self.cmb_policy.setCurrentIndex(self.cmb_policy.count() - 1)
        else:
            self.cmb_policy.setCurrentIndex(0)

    def update_state(self, snap):
        kernel = snap.get("kernel") or {}
        ov = snap.get("override") or {}
        cur_mode = (kernel.get("mode") or "rule").lower()

        self.btn_rule_mode.setObjectName("PrimaryBtn" if cur_mode == "rule" else "GhostBtn")
        self.btn_global_mode.setObjectName("PrimaryBtn" if cur_mode == "global" else "GhostBtn")
        for b in (self.btn_rule_mode, self.btn_global_mode):
            b.style().unpolish(b)
            b.style().polish(b)

        # 更新策略组下拉选项（保留当前选中值）
        cur_data = self.cmb_policy.currentData() or (ov.get("settings") or {}).get("targetPolicy") or "AUTO"
        selectors = (ov.get("routing") or {}).get("selectors") or []
        self._loading_ui = True
        self.cmb_policy.clear()
        self.cmb_policy.addItem("自动匹配当前订阅主代理组（推荐，跨订阅通用）", "AUTO")
        for g in selectors:
            self.cmb_policy.addItem("固定分组：%s" % pretty(g), g)
        self._select_policy_combo(cur_data)
        self._loading_ui = False

        if not kernel.get("ok"):
            self.badge_rules.setText("内核未连接")
            self.badge_rules.set_level("bad")
        elif ov.get("all_active"):
            self.badge_rules.setText("内核已生效 %d/%d 条" % (ov.get("active_rules", 0), ov.get("total_rules", 0)))
            self.badge_rules.set_level("ok")
        else:
            self.badge_rules.setText("待生效 %d/%d 条" % (ov.get("active_rules", 0), ov.get("total_rules", 0)))
            self.badge_rules.set_level("warn")

        persist_ok = bool(ov.get("script_managed")) and not bool(ov.get("merge_has_broken_key"))
        if persist_ok:
            self.badge_files.setText("全局 Script.js / Merge.yaml 已同步")
            self.badge_files.set_level("ok")
        else:
            self.badge_files.setText("全局覆写文件待更新")
            self.badge_files.set_level("warn")

        tgrp = pretty(ov.get("target_group") or "—")
        tnode = pretty(ov.get("exit_node") or "—")
        self.lbl_target.setText("生效出口：%s → %s" % (tgrp, tnode))

    def _add_domain(self):
        norm = override.normalize_rule_spec(self.inp_domain.text())
        if not norm:
            return
        existing = override.parse_rules_text(self.editor.toPlainText())
        key = ",".join(norm.split(",")[:2]).lower()
        filtered = [r for r in existing if ",".join(r.split(",")[:2]).lower() != key]
        updated = [norm] + filtered
        self.editor.setPlainText("\n".join(updated))
        self.inp_domain.clear()
        self._dirty = True

    def _restore_defaults(self):
        existing = override.parse_rules_text(self.editor.toPlainText())
        merged = list(paths.DEFAULT_FORCE_RULES)
        default_keys = {",".join(r.split(",")[:2]).lower() for r in merged}
        for r in existing:
            if ",".join(r.split(",")[:2]).lower() not in default_keys:
                merged.append(r)
        self.editor.setPlainText("\n".join(merged))
        self._dirty = True

    def _fill_from_targets(self):
        state = targets.load_services_state()
        merged = targets.merge_rules_for_enabled(state, self.editor.toPlainText().splitlines())
        self.editor.setPlainText("\n".join(merged))
        self._dirty = True

    def _set_mode(self, mode):
        self.btn_rule_mode.setEnabled(False)
        self.btn_global_mode.setEnabled(False)

        def done(result):
            ok, msg = result
            self.btn_rule_mode.setEnabled(True)
            self.btn_global_mode.setEnabled(True)
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh(deep=True)

        self.app.run_task(lambda: actions.set_clash_mode(mode), done)

    def _save_and_apply(self):
        rules = override.parse_rules_text(self.editor.toPlainText())
        if self.chk_enabled.isChecked() and not rules:
            QMessageBox.warning(
                self, "规则为空",
                "请至少保留一条强制代理规则，或点击「恢复地区完整性默认规则」/「按目标页已启用项填充」。",
            )
            return
        cfg = {
            "enabled": self.chk_enabled.isChecked(),
            "targetPolicy": self.cmb_policy.currentData() or "AUTO",
            "forceIpv6Off": self.chk_ipv6.isChecked(),
            "storeSelected": self.chk_store.isChecked(),
            "disableSystemHosts": self.chk_hosts.isChecked(),
            "rules": rules,
        }
        self.btn_save.setEnabled(False)
        self.btn_save.setText("正在写入并重载内核…")

        def work():
            return override.apply_override(cfg, reload_kernel=True)

        def done(result):
            ok, logs = result
            self.btn_save.setEnabled(True)
            self.btn_save.setText("保存覆写并立即重载内核")
            for line in logs:
                self.app.log(line)
            if ok:
                self._loading_ui = True
                self.editor.setPlainText("\n".join(rules))
                self._dirty = False
                self._loading_ui = False
                QMessageBox.information(
                    self, "已生效",
                    "\n".join(logs) + "\n\n现在可在「规则模式」下保持国内网站直连，同时列表中的域名将始终强制走代理。",
                )
            else:
                QMessageBox.warning(self, "部分失败", "\n".join(logs))
            self.app.refresh(deep=True)

        self.app.run_task(work, done)


class NodesPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._all = []
        self._results = {}  # name -> (delay, res)；切页后保留
        self._finding = False
        self._pending_find = False
        self._stop_requested = False
        self._probe_cols = list(targets.NODE_PROBE_COLUMNS)  # [(id, title), ...]
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.current = QLabel("当前出口：—")
        self.current.setWordWrap(True)
        bar.addWidget(self.current, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索节点名（如 日本 / 新加坡 / 美国）…")
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search, 1)
        root.addLayout(bar)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_reload = button("刷新列表")
        self.btn_reload.clicked.connect(lambda: self.reload(preserve_results=False))
        actions.addWidget(self.btn_reload)
        self.btn_test = button("实测全部")
        self.btn_test.setToolTip("按当前表格（含搜索过滤）一轮轮测完全部节点；可随时停止")
        self.btn_test.clicked.connect(self._test_all)
        actions.addWidget(self.btn_test)
        self.btn_find = button("测合格并切换", "primary")
        self.btn_find.setToolTip("按延迟与地区优先测完全部可达节点，找到合格后切换；可随时停止")
        self.btn_find.clicked.connect(self.find_valid_and_switch)
        actions.addWidget(self.btn_find)
        self.btn_stop = button("停止测试", "danger")
        self.btn_stop.setVisible(False)
        self.btn_stop.clicked.connect(self._request_stop)
        actions.addWidget(self.btn_stop)
        self.btn_switch = button("切换到选中")
        self.btn_switch.clicked.connect(self._switch)
        actions.addWidget(self.btn_switch)
        actions.addStretch(1)
        root.addLayout(actions)

        headers = ["节点", "延迟"] + [title for _sid, title in self._probe_cols]
        self.table = _table(headers, stretch=0)
        self.table.doubleClicked.connect(lambda *_: self._switch())
        root.addWidget(self.table, 1)

        self.hint = QLabel(self._default_hint())
        self.hint.setObjectName("PageHint")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

    def _default_hint(self):
        req = targets.required_probe_ids_for_switch()
        labels = []
        for sid in req:
            svc = targets.get_service(sid) or {}
            labels.append(svc.get("column") or svc.get("title") or sid)
        req_txt = " + ".join(labels) or "地区完整性"
        return (
            "「实测全部」：当前列表一轮轮测完（不限 6/12）；「测合格并切换」同理测可达节点，"
            "合格标准为「%s」全部通过后切到延迟最低的。测试中可点「停止测试」。"
            "切到其它页再回来会保留已测结果。Codex 列含 api.openai.com。"
            % req_txt
        )

    def on_page_enter(self):
        """切回本页：保留实测缓存；列表空则加载，否则只刷新出口文案。"""
        if self._finding:
            return
        if not self._all:
            self.reload(preserve_results=True)
        else:
            self._refresh_current_label()
            # 搜索过滤下的表格若被别的逻辑清空，用缓存重绘
            if self.table.rowCount() == 0 and self._all:
                text = (self.search.text() or "").strip().lower()
                names = [n for n in self._all if text in n.lower()] if text else list(self._all)
                self._fill(names)

    def reload(self, preserve_results=True):
        if self._finding:
            return
        if not preserve_results:
            self._results.clear()
        self.btn_reload.setEnabled(False)

        def work():
            cfg = clash_api.configs()
            proxies_map = clash_api.proxies().get("proxies") or {}
            routing = clash_api.detect_routing_groups(proxies_map)
            mode = cfg.get("mode") or "rule"
            active_grp = "GLOBAL" if mode == "global" else routing["primary"]
            members = (proxies_map.get(active_grp) or {}).get("all") or (proxies_map.get("GLOBAL") or {}).get("all") or []
            eff_node = clash_api.resolve_exit_node(active_grp, proxies_map)
            non_leaf = {
                k for k, v in proxies_map.items()
                if isinstance(v, dict) and v.get("type") in ("Selector", "URLTest", "Fallback", "LoadBalance")
            }
            return {
                "all": members,
                "group": active_grp,
                "now": eff_node,
                "sync_groups": routing["sync_groups"],
                "non_leaf": non_leaf,
            }

        def done(data):
            self.btn_reload.setEnabled(True)
            non_leaf = data.get("non_leaf") or set()
            self._all = [n for n in (data.get("all") or []) if _is_node(n, non_leaf)]
            # 丢掉已不在列表里的缓存
            self._results = {k: v for k, v in self._results.items() if k in set(self._all)}
            sync_str = " / ".join(pretty(g) for g in (data.get("sync_groups") or []))
            self.current.setText(
                "当前出口：%s → %s（同步组：%s）"
                % (pretty(data.get("group") or "—"), pretty(data.get("now") or "—"), sync_str)
            )
            text = (self.search.text() or "").strip().lower()
            names = [n for n in self._all if text in n.lower()] if text else list(self._all)
            self._fill(names)
            if self._pending_find:
                self._pending_find = False
                self.find_valid_and_switch(after_reload=True)

        def failed(msg):
            self.btn_reload.setEnabled(True)
            self._pending_find = False
            self.app.log("读取节点失败：" + msg)

        self.app.run_task(work, done, failed)

    def _fill(self, names):
        self.table.setRowCount(len(names))
        for r, name in enumerate(names):
            item = _cell(pretty(name))
            item.setData(Qt.UserRole, name)
            item.setToolTip(name)
            self.table.setItem(r, 0, item)
            cached = self._results.get(name)
            if cached:
                self.table.setItem(r, 1, _cell("—"))
                for i, (_sid, _title) in enumerate(self._probe_cols):
                    self.table.setItem(r, 2 + i, _probe_status_cell(None))
            else:
                self.table.setItem(r, 1, _cell("—"))
                for i, (_sid, _title) in enumerate(self._probe_cols):
                    self.table.setItem(r, 2 + i, _probe_status_cell(None))
        # 统一用缓存回填，避免切页/过滤丢结果
        for name in names:
            cached = self._results.get(name)
            if cached:
                self._apply_node_result(name, cached[0], cached[1], store=False)
        cached_n = sum(1 for n in names if n in self._results)
        extra = "已缓存实测 %d 个。" % cached_n if cached_n else ""
        self.hint.setText("共 %d 个节点。%s%s" % (len(names), extra, self._default_hint()))

    def _filter(self, text):
        if self._finding:
            return
        text = (text or "").strip().lower()
        names = [n for n in self._all if text in n.lower()] if text else list(self._all)
        self._fill(names)

    def _table_names(self):
        names = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item:
                names.append(item.data(Qt.UserRole) or item.text())
        return names

    def _row_of(self):
        mapping = {}
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item:
                mapping[item.data(Qt.UserRole) or item.text()] = r
        return mapping

    def _apply_node_result(self, name, delay, res, store=True):
        if store and name:
            self._results[name] = (delay, res or {})
        r = self._row_of().get(name)
        if r is None:
            return
        d_cell = _cell("%d ms" % delay if delay is not None else "超时")
        d_cell.setForeground(QColor(theme.ACCENT if delay is not None else theme.DANGER))
        self.table.setItem(r, 1, d_cell)

        services = (res or {}).get("services") or {}
        for i, (sid, _title) in enumerate(self._probe_cols):
            svc = services.get(sid)
            if svc is None and sid == "integrity" and ("google_ok" in (res or {}) or "detail" in (res or {})):
                # 兼容旧单测结果结构
                ok = res.get("ok")
                detail = res.get("detail") or ""
                if res.get("gemini_restricted"):
                    ok = False
                    detail = detail or "Gemini 锁区"
                elif res.get("code") in (301, 302, 303, 307, 308):
                    ok = False
                    detail = "Google 探测被重定向到受限地区页"
                self.table.setItem(r, 2 + i, _probe_status_cell(ok, detail))
            elif svc is None:
                self.table.setItem(r, 2 + i, _probe_status_cell(False, (res or {}).get("detail") or "未测"))
            else:
                self.table.setItem(
                    r, 2 + i,
                    _probe_status_cell(bool(svc.get("ok")), svc.get("detail") or ""),
                )

    def _request_stop(self):
        self._stop_requested = True
        self.btn_stop.setEnabled(False)
        self.btn_stop.setText("正在停止…")
        self.hint.setText("已请求停止，完成当前节点后结束…")

    def _set_finding(self, busy, active="find", progress_text=None):
        self._finding = busy
        self.btn_find.setEnabled(not busy)
        self.btn_test.setEnabled(not busy)
        self.btn_switch.setEnabled(not busy)
        self.btn_reload.setEnabled(not busy)
        self.search.setEnabled(not busy)
        self.btn_stop.setVisible(busy)
        self.btn_stop.setEnabled(busy)
        self.btn_stop.setText("停止测试")
        if busy:
            self._stop_requested = False
            self._finding_active = active
            label = progress_text or ("测合格中…" if active == "find" else "实测中…")
            if active == "find":
                self.btn_find.setText(label)
            else:
                self.btn_test.setText(label)
        else:
            self._stop_requested = False
            self._finding_active = None
            self.btn_find.setText("测合格并切换")
            self.btn_test.setText("实测全部")

    def find_valid_and_switch(self, after_reload=False):
        """测当前列表（有搜索则仅过滤结果）中的合格节点，并切到最优。"""
        if self._finding:
            return
        names = self._table_names()
        if not names and not after_reload:
            # 从总览跳入时列表可能尚未刷完：先 reload，完成后再测
            self._pending_find = True
            self.reload(preserve_results=True)
            return
        if not names:
            self.app.log("没有可测节点，请先刷新列表或调整搜索")
            return
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)

        self._set_finding(True, active="find", progress_text="测延迟中…")
        self.hint.setText("正在测合格节点（候选 %d 个，可停止）…" % len(names))

        def work(progress_emit):
            return actions.find_valid_and_switch(
                port, names,
                progress_cb=progress_emit,
                max_probes=None,
                should_stop=lambda: self._stop_requested,
            )

        def on_progress(payload):
            if not isinstance(payload, dict):
                return
            phase = payload.get("phase")
            msg = payload.get("msg") or ""
            if phase == "delay":
                self.btn_find.setText("测延迟中…")
                if msg:
                    self.hint.setText(msg)
            elif phase == "probe":
                idx = payload.get("index") or 0
                total = payload.get("total") or 0
                self.btn_find.setText("实测 %d/%d…" % (idx, total) if total else "实测中…")
                if msg:
                    self.hint.setText(msg)
            elif phase == "result":
                self._apply_node_result(
                    payload.get("name"), payload.get("delay"), payload.get("res") or {},
                )
            elif phase == "switch" and msg:
                self.btn_find.setText("切换中…")
                self.hint.setText(msg)

        def done(result):
            self._set_finding(False)
            ok = bool(result.get("ok"))
            msg = result.get("msg") or ""
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.hint.setText(msg + "　已测结果会保留；可再「切换到选中」改选。")
            if not ok and not result.get("stopped"):
                QMessageBox.warning(self, "未切到合格节点", msg or "未找到合格节点")
            # 保留表格实测标记，只刷新出口文案与总览
            self._refresh_current_label()
            self.app.refresh(deep=True)
            running = checks.running_ai_clients(self.app.snap.get("procs") or {})
            if ok and running:
                titles = "、".join(c["title"] for c in running)
                self.app.log("提示：%s 已在运行，建议退出后再开以应用新出口" % titles)

        def failed(err):
            self._set_finding(False)
            self.app.log("测合格失败：" + err)
            QMessageBox.warning(self, "测合格失败", err)

        self.app.run_task(work, done, failed, on_progress=on_progress)

    def _refresh_current_label(self):
        """不重建表格，只更新「当前出口」文案。"""

        def work():
            cfg = clash_api.configs()
            proxies_map = clash_api.proxies().get("proxies") or {}
            routing = clash_api.detect_routing_groups(proxies_map)
            mode = cfg.get("mode") or "rule"
            active_grp = "GLOBAL" if mode == "global" else routing["primary"]
            eff_node = clash_api.resolve_exit_node(active_grp, proxies_map)
            return {
                "group": active_grp,
                "now": eff_node,
                "sync_groups": routing["sync_groups"],
            }

        def done(data):
            sync_str = " / ".join(pretty(g) for g in (data.get("sync_groups") or []))
            self.current.setText(
                "当前出口：%s → %s（同步组：%s）"
                % (pretty(data.get("group") or "—"), pretty(data.get("now") or "—"), sync_str)
            )

        self.app.run_task(work, done)

    def _test_all(self):
        """按当前表格一轮轮测完全部节点（可停止）。"""
        if self._finding:
            return
        port = int(self.app.snap.get("kernel", {}).get("port") or paths.DEFAULT_PORT)
        names = self._table_names()
        if not names:
            self.app.log("没有可测节点，请先刷新列表")
            return
        self._set_finding(True, active="test", progress_text="测延迟中…")
        self.hint.setText("正在实测全部 %d 个节点（可停止）…" % len(names))

        def work(progress_emit):
            return actions.test_nodes_batch(
                port, names,
                progress_cb=progress_emit,
                should_stop=lambda: self._stop_requested,
            )

        def on_progress(payload):
            if not isinstance(payload, dict):
                return
            phase = payload.get("phase")
            msg = payload.get("msg") or ""
            if phase == "delay":
                self.btn_test.setText("测延迟中…")
                if msg:
                    self.hint.setText(msg)
            elif phase == "probe":
                idx = payload.get("index") or 0
                total = payload.get("total") or 0
                self.btn_test.setText("实测 %d/%d…" % (idx, total) if total else "实测中…")
                if msg:
                    self.hint.setText(msg)
            elif phase == "result":
                self._apply_node_result(
                    payload.get("name"), payload.get("delay"), payload.get("res") or {},
                )

        def done(payload):
            self._set_finding(False)
            if isinstance(payload, dict):
                results = payload.get("results") or []
                stopped = bool(payload.get("stopped"))
                msg = payload.get("msg") or (
                    "已停止：测完 %d/%d" % (len(results), len(names))
                    if stopped else
                    "节点实测完成：%d 个（已恢复原节点选择）" % len(results)
                )
            else:
                # 兼容旧返回 list
                results = payload or []
                for name, delay, res in results:
                    self._apply_node_result(name, delay, res)
                msg = "节点实测完成：%d 个（已恢复原节点选择）" % len(results)
            self.hint.setText(msg + "　切页后结果会保留。")
            self.app.log(msg)

        def failed(err):
            self._set_finding(False)
            self.app.log("实测失败：" + err)

        self.app.run_task(work, done, failed, on_progress=on_progress)

    def _switch(self):
        if self._finding:
            return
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
            # 保留实测缓存，只刷新列表成员与出口
            self.reload(preserve_results=True)
            self.app.refresh(deep=True)

        self.app.run_task(lambda: actions.switch_node(name), done)


class SettingsPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 8, 0)
        root.setSpacing(14)

        theme_card = Card("外观主题")
        trow = QHBoxLayout()
        trow.setSpacing(10)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("暗色主题（Evidlane Dark）", "dark")
        self.theme_combo.addItem("亮色主题（Evidlane Light）", "light")
        cur = paths.get_theme_mode()
        self.theme_combo.setCurrentIndex(0 if cur == "dark" else 1)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        trow.addWidget(self.theme_combo, 1)
        theme_card.box().addLayout(trow)
        theme_tip = QLabel(
            "主题偏好写入 data/settings.json，下次启动自动恢复。"
            "视觉对齐 VCT/Evidlane：青绿可操作、同层同色、少嵌套。"
        )
        theme_tip.setObjectName("PageHint")
        theme_tip.setWordWrap(True)
        theme_card.box().addWidget(theme_tip)
        root.addWidget(theme_card)

        chrome_card = Card("Chrome 系浏览器")
        self.lbl_chrome = QLabel("检测中…")
        self.lbl_chrome.setObjectName("PageHint")
        self.lbl_chrome.setWordWrap(True)
        chrome_card.box().addWidget(self.lbl_chrome)
        self.lnk_chrome = QLabel("")
        self.lnk_chrome.setObjectName("ChromeBarLink")
        self.lnk_chrome.setOpenExternalLinks(True)
        self.lnk_chrome.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.lnk_chrome.setWordWrap(True)
        chrome_card.box().addWidget(self.lnk_chrome)
        chrome_tip = QLabel(
            "未安装时可从 GitHub 下载 Chromium。下载地址可在 config.json 的 chromeDownloadUrl 修改。"
        )
        chrome_tip.setObjectName("PageHint")
        chrome_tip.setWordWrap(True)
        chrome_card.box().addWidget(chrome_tip)
        root.addWidget(chrome_card)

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
        tip = QLabel("会同时修改内核、config.yaml、clash-verge.yaml、系统代理与环境变量。"
                     "7898–7997 是 Windows 保留段，建议 7998。")
        tip.setObjectName("PageHint")
        tip.setWordWrap(True)
        port_card.box().addWidget(tip)
        root.addWidget(port_card)

        proxy_card = Card("系统代理（WinINET）")
        prow = QHBoxLayout()
        self.chk_proxy = _wrap_check("启用系统代理", False)
        self.chk_proxy.stateChanged.connect(self._toggle_proxy)
        prow.addWidget(self.chk_proxy, 1)
        proxy_card.box().addLayout(prow)
        self.lbl_bypass = QLabel("代理绕过列表（ProxyOverride）：读取中…")
        self.lbl_bypass.setObjectName("PageHint")
        self.lbl_bypass.setWordWrap(True)
        proxy_card.box().addWidget(self.lbl_bypass)
        root.addWidget(proxy_card)

        env_card = Card("代理环境变量（HKCU\\Environment）")
        env_tip = QLabel(
            "部分 AI 客户端（如 Antigravity language_server、Codex CLI）只读环境变量，"
            "不跟系统代理。按钮在表格上方，互不重叠。"
        )
        env_tip.setObjectName("PageHint")
        env_tip.setWordWrap(True)
        env_card.box().addWidget(env_tip)
        ebtns = QHBoxLayout()
        ebtns.setSpacing(10)
        self.btn_env = button("重设 8 个变量")
        self.btn_env.clicked.connect(self._reset_env)
        self.btn_clear_env = button("清理代理环境变量")
        self.btn_clear_env.clicked.connect(self._clear_env)
        ebtns.addWidget(self.btn_env)
        ebtns.addWidget(self.btn_clear_env)
        ebtns.addStretch(1)
        env_card.box().addLayout(ebtns)
        self.env_table = _table(["变量", "值"], stretch=1)
        self.env_table.setMinimumHeight(160)
        self.env_table.setMaximumHeight(240)
        env_card.box().addWidget(self.env_table)
        root.addWidget(env_card)
        root.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def update_state(self, snap):
        self._loading = True
        kernel = snap["kernel"]
        if kernel.get("port"):
            self.port.setValue(int(kernel["port"]))
        sysproxy = snap["sysproxy"]
        self.chk_proxy.setChecked(bool(sysproxy["enable"]))
        ov_raw = sysproxy.get("override") or ""
        tokens = [t.strip() for t in ov_raw.split(";") if t.strip()]
        preview = "；".join(tokens[:4]) + (" …" if len(tokens) > 4 else "")
        self.lbl_bypass.setText(
            "当前保留 %d 项系统代理绕过设置（只读保护，本工具不会改动）：%s"
            % (len(tokens), preview or "无")
        )
        self.lbl_bypass.setToolTip(ov_raw)

        env = snap["env"]
        rows = [(n, env.get(n, "")) for n in
                ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")]
        self.env_table.setRowCount(len(rows))
        for r, (name, value) in enumerate(rows):
            self.env_table.setItem(r, 0, _cell(name))
            self.env_table.setItem(r, 1, _cell(value or "（未设置）"))

        chrome = snap.get("chrome") or browser.detect()
        self.lbl_chrome.setText(chrome.get("message") or "—")
        if chrome.get("status") == "not_installed":
            url = paths.CHROME_DOWNLOAD_URL
            self.lnk_chrome.setText('<a href="%s">%s</a>' % (url, url))
            self.lnk_chrome.setVisible(True)
        elif chrome.get("browsers"):
            paths_txt = "；".join(
                "%s → %s" % (b["name"], b["path"]) for b in chrome["browsers"][:4]
            )
            self.lnk_chrome.setText(paths_txt)
            self.lnk_chrome.setVisible(True)
        else:
            self.lnk_chrome.clear()
            self.lnk_chrome.setVisible(False)

        mode = paths.get_theme_mode()
        idx = 0 if mode == "dark" else 1
        if self.theme_combo.currentIndex() != idx:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(idx)
            self.theme_combo.blockSignals(False)
        self._loading = False

    def _on_theme_changed(self, _index):
        if self._loading:
            return
        mode = self.theme_combo.currentData()
        if hasattr(self.app, "apply_theme"):
            self.app.apply_theme(mode)

    def _apply_port(self):
        port = int(self.port.value())
        self.app.target_port = port
        paths.save_settings({"port": port}, merge=True)
        self.app.run_task(lambda: actions.repair(port), self._repaired)

    def _repaired(self, result):
        logs, ok = result
        for line in logs:
            self.app.log(line)
        if ok:
            QMessageBox.information(self, "完成", "端口与全局覆写已同步应用。")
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

    def _clear_env(self):
        def done(result):
            ok, msg = result
            self.app.log(("✔ " if ok else "✘ ") + msg)
            self.app.refresh()

        self.app.run_task(actions.clear_env_vars, done)


class DiagnosePage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.report = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_run = button("运行完整诊断", "primary")
        self.btn_run.setToolTip("含覆写与地区完整性 / Gemini 实测")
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
            self.btn_run.setText("运行完整诊断（含覆写与地区完整性 / Gemini 实测）")
            snap, items = payload
            self.table.setRowCount(len(items))
            lines = [paths.APP_NAME + " · 诊断报告",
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
            self.btn_run.setText("运行完整诊断（含覆写与地区完整性 / Gemini 实测）")
            self.app.log("诊断失败：" + msg)

        self.app.run_task(work, done, failed)

    def _copy(self):
        if not self.report:
            return
        QApplication.clipboard().setText(self.report)
        self.app.log("诊断报告已复制到剪贴板")
