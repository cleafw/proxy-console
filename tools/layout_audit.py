# -*- coding: utf-8 -*-
"""启动主窗口，逐页检查兄弟控件几何重叠，并截图。退出码：有重叠=1。"""
import os
import sys
import time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(APP, "src")
OUT = os.path.join(APP, "data", "layout_audit")
sys.path.insert(0, SRC)

from PyQt5.QtCore import QRect, Qt, QTimer  # noqa: E402
from PyQt5.QtWidgets import (  # noqa: E402
    QApplication, QAbstractButton, QLabel, QWidget,
)

from core import paths  # noqa: E402
from ui import theme  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


PAGES = [
    ("overview", "总览"),
    ("targets", "目标"),
    ("override", "覆写"),
    ("nodes", "节点"),
    ("settings", "设置"),
    ("diagnose", "诊断"),
]


def _visible(w):
    return w.isVisible() and w.width() > 1 and w.height() > 1


def _global_rect(w):
    tl = w.mapToGlobal(w.rect().topLeft())
    return QRect(tl, w.size())


def _interesting(w):
    if isinstance(w, (QAbstractButton, QLabel)):
        return True
    name = w.objectName() or ""
    return name in ("Card", "PageHint", "BannerTitle", "BannerSub", "BigNum")


def audit_page(page):
    """返回 [(a_path, b_path, intersect)] 重叠对。"""
    issues = []
    widgets = [w for w in page.findChildren(QWidget) if _visible(w) and _interesting(w)]
    # 同父兄弟才比，避免父子包含误报
    by_parent = {}
    for w in widgets:
        by_parent.setdefault(w.parentWidget(), []).append(w)
    for parent, kids in by_parent.items():
        if parent is None or len(kids) < 2:
            continue
        for i in range(len(kids)):
            for j in range(i + 1, len(kids)):
                a, b = kids[i], kids[j]
                ra, rb = a.geometry(), b.geometry()
                inter = ra.intersected(rb)
                # 忽略贴边 1px、以及明显包含关系（少见）
                if inter.width() < 4 or inter.height() < 4:
                    continue
                if ra.contains(rb) or rb.contains(ra):
                    continue
                ta = (a.text() if hasattr(a, "text") else "") or a.objectName() or a.__class__.__name__
                tb = (b.text() if hasattr(b, "text") else "") or b.objectName() or b.__class__.__name__
                issues.append((ta[:40], tb[:40], inter.width(), inter.height()))
    return issues


def main():
    os.makedirs(OUT, exist_ok=True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    paths.ensure_dirs()
    theme.apply(app, paths.get_theme_mode())
    win = MainWindow()
    win.resize(1160, 820)
    win.show()
    app.processEvents()

    report_path = os.path.join(OUT, "report.txt")
    lines = []
    failed = []

    def shot(name):
        path = os.path.join(OUT, "%s.png" % name)
        pix = win.grab()
        pix.save(path)
        return path

    # 停掉定时深刷，改用一次同步 refresh 填数据
    for t in win.findChildren(QTimer):
        t.stop()
    try:
        win.refresh(deep=False)
    except Exception as exc:
        lines.append("refresh warn: %s" % exc)
    app.processEvents()
    time.sleep(0.8)
    app.processEvents()

    for key, title in PAGES:
        win._switch(key)
        app.processEvents()
        # 等布局 / 延迟 refit
        for _ in range(10):
            app.processEvents()
            time.sleep(0.05)
        page = win.pages.get(key)
        if page and hasattr(page, "_refit_overview_tables"):
            page._refit_overview_tables()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()

        page = win.pages[key]
        issues = audit_page(page)

        # 目标页：三钮几何必须纵向分离
        if key == "targets":
            for sid, card in (page._cards or {}).items():
                btns = [card["btn_test"], card["btn_apply"], card["btn_remove"]]
                for i in range(len(btns) - 1):
                    a, b = btns[i], btns[i + 1]
                    if not (_visible(a) and _visible(b)):
                        issues.append(("hidden", sid, 0, 0))
                        continue
                    ga, gb = a.geometry(), b.geometry()
                    if ga.bottom() >= gb.top():
                        issues.append(
                            (
                                "%s/%s" % (sid, a.text()),
                                b.text(),
                                ga.bottom() - gb.top() + 1,
                                1,
                            )
                        )
                # tip/table 类：脚注在表格外
        if key == "overview" and hasattr(page, "port_table") and hasattr(page, "port_tip"):
            page._refit_overview_tables()
            for _ in range(6):
                app.processEvents()
                time.sleep(0.03)
            pt, tip = page.port_table, page.port_tip
            if _visible(pt) and _visible(tip):
                gap = tip.geometry().y() - (pt.geometry().y() + pt.geometry().height())
                if gap < 0:
                    issues.append(("port_table", "port_tip", -gap, 1))
                lines.append("  overview tip-gap=%s table_h=%s" % (gap, pt.height()))

        shot(key)
        if issues:
            failed.append(key)
            lines.append("[%s] FAIL %d overlaps" % (title, len(issues)))
            for ta, tb, iw, ih in issues[:20]:
                lines.append("  - overlap %dx%d | %r ↔ %r" % (iw, ih, ta, tb))
        else:
            lines.append("[%s] OK" % title)

    # 顶栏也查一下
    top_issues = audit_page(win.centralWidget())
    # 过滤掉跨页无关的大量噪声：只看 TopBar 一带
    topbar_hits = []
    for ta, tb, iw, ih in top_issues:
        if "刷新" in (ta + tb) or "暗色" in (ta + tb) or "亮色" in (ta + tb):
            topbar_hits.append((ta, tb, iw, ih))
    if topbar_hits:
        lines.append("[顶栏] FAIL %d" % len(topbar_hits))
        for ta, tb, iw, ih in topbar_hits[:10]:
            lines.append("  - overlap %dx%d | %r ↔ %r" % (iw, ih, ta, tb))
        failed.append("topbar")
    else:
        lines.append("[顶栏] checked")

    text = "\n".join(lines) + "\n"
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    print("report:", report_path)
    code = 1 if failed else 0
    try:
        win.close()
        app.quit()
    except Exception:
        pass
    # Qt/PyQt 析构偶发 buffer overrun，直接退出避免误报失败
    os._exit(code)


if __name__ == "__main__":
    main()
