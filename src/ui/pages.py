# -*- coding: utf-8 -*-
"""六个页面：总览 / 覆写 / 节点 / 启动 / 设置 / 诊断。"""
import re
import time

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from core import actions, checks, clash_api, override, paths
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
    "环境变量 HTTP_PROXY": (
        "命令行 / Antigravity",
        "Antigravity 的后台进程与 CLI 工具读环境变量。这里指错会报网络错误。",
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
        bl.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(3)
        self.banner_title = QLabel("正在读取状态…")
        self.banner_title.setObjectName("BannerTitle")
        self.banner_sub = QLabel("")
        self.banner_sub.setObjectName("BannerSub")
        left.addWidget(self.banner_title)
        left.addWidget(self.banner_sub)
        bl.addLayout(left, 1)

        self.btn_mode = button("切到规则模式")
        self.btn_mode.clicked.connect(self._toggle_mode)
        bl.addWidget(self.btn_mode)

        self.btn_repair = button("一键修复", "primary")
        self.btn_repair.clicked.connect(self._repair)
        bl.addWidget(self.btn_repair)
        root.addWidget(self.banner)

        grid = QHBoxLayout()
        grid.setSpacing(12)
        self.tile_port = StatTile("Clash 端口与模式", "—")
        self.tile_node = StatTile("生效出口节点", "—")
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
        tip = QLabel("四路端口一致 + 全局扩展覆写生效，即可在「规则模式」下国内直连、Gemini / Antigravity 稳定走代理。")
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

    def update_state(self, snap):
        kernel = snap["kernel"]
        ov = snap.get("override") or {}
        issues = snap["issues"]
        fails = [i for i in issues if i["level"] == "fail"]
        warns = [i for i in issues if i["level"] == "warn"]

        cur_mode = (kernel.get("mode") or "rule").lower()
        self.btn_mode.setVisible(bool(kernel.get("ok")))
        self.btn_mode.setText("切到全局模式" if cur_mode == "rule" else "切到规则模式（推荐）")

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


class OverridePage(QWidget):
    """全局扩展覆写配置页：管理强制走代理域名、全局选项及规则模式热重载。"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._dirty = False
        self._loading_ui = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # 顶部运行模式与生效状态条
        top_card = Card("运行模式与内核覆写状态")
        trow = QHBoxLayout()
        trow.setSpacing(10)
        self.badge_rules = Badge("检测中…", "info")
        self.badge_files = Badge("文件检测中…", "info")
        self.lbl_target = QLabel("当前生效分组：—")
        self.lbl_target.setObjectName("PageHint")
        trow.addWidget(self.badge_rules)
        trow.addWidget(self.badge_files)
        trow.addWidget(self.lbl_target, 1)

        self.btn_rule_mode = button("规则模式（推荐：国内直连）")
        self.btn_rule_mode.clicked.connect(lambda: self._set_mode("rule"))
        self.btn_global_mode = button("全局模式")
        self.btn_global_mode.clicked.connect(lambda: self._set_mode("global"))
        trow.addWidget(self.btn_rule_mode)
        trow.addWidget(self.btn_global_mode)
        top_card.box().addLayout(trow)
        root.addWidget(top_card)

        # 中部左右分栏：左侧规则编辑器，右侧全局扩展覆写选项
        mid = QHBoxLayout()
        mid.setSpacing(12)

        rules_card = Card("始终走代理的前置规则（Prepend Rules · 优先级高于订阅直连规则）")
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.inp_domain = QLineEdit()
        self.inp_domain.setPlaceholderText("输入要强制走代理的域名或规则，如 gemini.google.com 或 claude.ai")
        self.inp_domain.returnPressed.connect(self._add_domain)
        add_row.addWidget(self.inp_domain, 1)
        self.btn_add = button("+ 添加")
        self.btn_add.clicked.connect(self._add_domain)
        add_row.addWidget(self.btn_add)
        self.btn_defaults = button("恢复默认 Gemini / Google 规则")
        self.btn_defaults.clicked.connect(self._restore_defaults)
        add_row.addWidget(self.btn_defaults)
        rules_card.box().addLayout(add_row)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("RuleEditor")
        self.editor.textChanged.connect(self._mark_dirty)
        rules_card.box().addWidget(self.editor, 1)

        rule_tip = QLabel(
            "每行一条：可直接写域名（自动转为 DOMAIN-SUFFIX,域名）或写 DOMAIN / DOMAIN-KEYWORD / IP-CIDR。"
            "如需强制某域名直连，可写 DOMAIN-SUFFIX,example.com,DIRECT。"
        )
        rule_tip.setObjectName("PageHint")
        rule_tip.setWordWrap(True)
        rules_card.box().addWidget(rule_tip)
        mid.addWidget(rules_card, 3)

        opt_card = Card("全局扩展覆写选项（Clash Verge 持久化）")
        self.chk_enabled = QCheckBox("启用强制代理前置规则")
        self.chk_enabled.setChecked(True)
        opt_card.box().addWidget(self.chk_enabled)

        opt_card.box().addSpacing(4)
        lbl_pol = QLabel("强制规则指向的代理策略组：")
        lbl_pol.setObjectName("PageHint")
        opt_card.box().addWidget(lbl_pol)
        self.cmb_policy = QComboBox()
        self.cmb_policy.addItem("自动匹配当前订阅主代理组（推荐，跨订阅通用）", "AUTO")
        opt_card.box().addWidget(self.cmb_policy)

        opt_card.box().addSpacing(6)
        self.chk_ipv6 = QCheckBox("强制关闭 IPv6（防直连暴露 CN 位置）")
        self.chk_store = QCheckBox("记忆节点选择（store-selected）")
        self.chk_hosts = QCheckBox("禁用系统 Hosts（防本地 DNS 污染）")
        for chk in (self.chk_ipv6, self.chk_store, self.chk_hosts):
            chk.setChecked(True)
            opt_card.box().addWidget(chk)

        opt_card.box().addSpacing(6)
        explain = QLabel(
            "工作原理：\n"
            "1. 自动清理旧 Merge.yaml 中在 Clash Verge 2.5+ 已失效的 prepend-rules 写法；\n"
            "2. 同步写入全局 Merge.yaml 与 Script.js，切换或更新任何订阅都不会丢失；\n"
            "3. 点击下方保存后立即热重载 Clash 内核生效，且不会改动你的系统代理绕过设置。"
        )
        explain.setObjectName("PageHint")
        explain.setWordWrap(True)
        opt_card.box().addWidget(explain)
        opt_card.box().addStretch(1)

        self.btn_save = button("保存覆写并立即重载内核", "primary")
        self.btn_save.setMinimumHeight(44)
        self.btn_save.clicked.connect(self._save_and_apply)
        opt_card.box().addWidget(self.btn_save)
        mid.addWidget(opt_card, 2)

        root.addLayout(mid, 1)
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
            QMessageBox.warning(self, "规则为空", "请至少保留一条强制代理规则，或点击「恢复默认 Gemini / Google 规则」。")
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

        log_card = Card("运行日志")
        self.log = LogView()
        log_card.box().addWidget(self.log)
        root.addWidget(log_card, 1)

    def update_state(self, snap):
        kernel = snap["kernel"]
        port = kernel.get("port") or paths.DEFAULT_PORT
        mode = kernel.get("mode") or "—"
        self.summary.setText(
            "端口 %d　·　模式 %s　·　生效出口 %s (%s)　·　代理 http://127.0.0.1:%d"
            % (
                port, mode,
                pretty(kernel.get("node") or "—"),
                pretty(kernel.get("group") or "GLOBAL"),
                port,
            )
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
        self.current = QLabel("当前出口：—")
        bar.addWidget(self.current, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索节点名（如 日本 / 新加坡 / 美国）…")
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

        self.table = _table(["节点", "延迟", "Google & Gemini 实测"], stretch=0)
        self.table.doubleClicked.connect(lambda *_: self._switch())
        root.addWidget(self.table, 1)

        self.hint = QLabel("双击行可多组同步切换（同时更新 GLOBAL、当前订阅主策略组及 AI/Google 分组，不影响直连组）。")
        self.hint.setObjectName("PageHint")
        root.addWidget(self.hint)

    def reload(self):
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
            sync_str = " / ".join(pretty(g) for g in (data.get("sync_groups") or []))
            self.current.setText(
                "当前出口：%s → %s（同步组：%s）"
                % (pretty(data.get("group") or "—"), pretty(data.get("now") or "—"), sync_str)
            )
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
        self.hint.setText("共 %d 个节点；「实测可见项」将逐个真实探测前 6 个节点的延迟与 Gemini 锁区情况（测完自动恢复原节点）。" % len(names))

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
        names = self._visible_names(limit=6)
        if not names:
            return
        self.btn_test.setEnabled(False)
        self.btn_test.setText("实测中…")

        def work():
            return actions.test_nodes_batch(port, names)

        def done(results):
            self.btn_test.setEnabled(True)
            self.btn_test.setText("实测可见项")
            row_of = {}
            for r in range(self.table.rowCount()):
                item = self.table.item(r, 0)
                if item:
                    row_of[item.data(Qt.UserRole) or item.text()] = r
            for name, delay, res in results:
                r = row_of.get(name)
                if r is None:
                    continue
                d_cell = _cell("%d ms" % delay if delay is not None else "超时")
                d_cell.setForeground(QColor(theme.ACCENT if delay is not None else theme.DANGER))
                self.table.setItem(r, 1, d_cell)

                if res.get("ok"):
                    label, color = "合格 (Google + Gemini 可用)", theme.ACCENT
                elif res.get("gemini_restricted"):
                    label, color = "Gemini 锁区 (%s)" % res.get("detail", "地区不支持"), theme.WARN
                elif res.get("code") in (301, 302, 303, 307, 308):
                    label, color = "Google 受限 (%s)" % res.get("redirect", ""), theme.WARN
                else:
                    label, color = "失败 (%s)" % (res.get("detail") or "不可达"), theme.DANGER
                cell = _cell(label)
                cell.setForeground(QColor(color))
                self.table.setItem(r, 2, cell)
            self.app.log("节点实测完成：%d 个（已恢复原节点选择）" % len(results))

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
            self.reload()
            self.app.refresh(deep=True)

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
        tip = QLabel("会同时修改内核、config.yaml、clash-verge.yaml、系统代理与环境变量。"
                     "7898–7997 是 Windows 保留段，建议 7998。")
        tip.setObjectName("PageHint")
        tip.setWordWrap(True)
        port_card.box().addWidget(tip)
        root.addWidget(port_card)

        proxy_card = Card("系统代理（WinINET）")
        prow = QHBoxLayout()
        self.chk_proxy = QCheckBox("启用系统代理")
        self.chk_proxy.stateChanged.connect(self._toggle_proxy)
        prow.addWidget(self.chk_proxy)
        prow.addStretch(1)
        proxy_card.box().addLayout(prow)
        self.lbl_bypass = QLabel("代理绕过列表（ProxyOverride）：读取中…")
        self.lbl_bypass.setObjectName("PageHint")
        self.lbl_bypass.setWordWrap(True)
        proxy_card.box().addWidget(self.lbl_bypass)
        root.addWidget(proxy_card)

        env_card = Card("代理环境变量（HKCU\\Environment）")
        self.env_table = _table(["变量", "值"])
        self.env_table.setMinimumHeight(148)
        env_card.box().addWidget(self.env_table)
        ebtns = QHBoxLayout()
        self.btn_env = button("重设 8 个变量")
        self.btn_env.clicked.connect(self._reset_env)
        self.btn_clear_env = button("清理代理环境变量")
        self.btn_clear_env.clicked.connect(self._clear_env)
        ebtns.addWidget(self.btn_env)
        ebtns.addWidget(self.btn_clear_env)
        ebtns.addStretch(1)
        env_card.box().addLayout(ebtns)
        root.addWidget(env_card, 1)

    def update_state(self, snap):
        self._loading = True
        kernel = snap["kernel"]
        if kernel.get("port"):
            self.port.setValue(int(kernel["port"]))
        sysproxy = snap["sysproxy"]
        self.chk_proxy.setChecked(bool(sysproxy["enable"]))
        ov_raw = sysproxy.get("override") or ""
        tokens = [t.strip() for t in ov_raw.split(";") if t.strip()]
        preview = "；".join(tokens[:8]) + (" …" if len(tokens) > 8 else "")
        self.lbl_bypass.setText(
            "当前保留 %d 项系统代理绕过设置（只读保护，Proxy Console 不会改动）：%s"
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
        self._loading = False

    def _apply_port(self):
        port = int(self.port.value())
        self.app.target_port = port
        paths.save_settings({"port": port})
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
        self.btn_run = button("运行完整诊断（含规则覆写与 Gemini 实测）", "primary")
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
            self.btn_run.setText("运行完整诊断（含规则覆写与 Gemini 实测）")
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
            self.btn_run.setText("运行完整诊断（含规则覆写与 Gemini 实测）")
            self.app.log("诊断失败：" + msg)

        self.app.run_task(work, done, failed)

    def _copy(self):
        if not self.report:
            return
        QApplication.clipboard().setText(self.report)
        self.app.log("诊断报告已复制到剪贴板")
