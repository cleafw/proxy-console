# -*- coding: utf-8 -*-
"""配色与全局 QSS —— 对齐 VCT/Evidlane 品牌 token（亮/暗双主题）。

规范来源：
  B:\\Leaf\\SoftProject\\python\\Pycharm\\Project\\MyProject\\VCTServer\\governance\\UX-UI-DESIGN-SPEC.md
  B:\\Leaf\\SoftProject\\python\\Pycharm\\Project\\MyProject\\VCTServer\\src\\css\\custom.css

原则：同层同色、少嵌套、卡片内控件不比卡片更黑；用边框/留白分层。
"""

# 当前生效的调色板名与颜色（apply 后更新，供 StatusDot / 表格着色读取）
MODE = "dark"
BG = SIDEBAR = CARD = CARD_HOVER = SURFACE = BORDER = TEXT = MUTED = ""
ACCENT = ACCENT_HOVER = ACCENT_SOFT = BLUE = WARN = DANGER = ON_ACCENT = ""
QSS = ""

PALETTES = {
    # Evidlane light: 冷灰绿底 / 浅表面 / 青绿可操作 / 深蓝结构
    "light": {
        "BG": "#DCE7E7",
        "SIDEBAR": "#E8F1F0",
        "CARD": "#F2F7F6",
        "CARD_HOVER": "#E5F0EE",
        "SURFACE": "#F2F7F6",  # 与 CARD 同层，避免灰底套黑底
        "BORDER": "#BDDCDA",
        "TEXT": "#08324B",
        "MUTED": "#48666B",
        "ACCENT": "#007D80",
        "ACCENT_HOVER": "#049EA0",
        "ACCENT_SOFT": "#DCEFEB",
        "ON_ACCENT": "#F6FFFE",
        "BLUE": "#006267",
        "WARN": "#BA7200",
        "DANGER": "#C0392B",
        "NAV_MUTED": "#5A757A",
        "NAV_ACTIVE_BG": "#DCEFEB",
        "BANNER_OK_BG": "#E5F3F0",
        "BANNER_OK_BD": "#BDDCDA",
        "BANNER_WARN_BG": "#FFF5D8",
        "BANNER_WARN_BD": "#E0C070",
        "BANNER_BAD_BG": "#FDECEC",
        "BANNER_BAD_BD": "#E8A0A0",
        "DANGER_BTN_BG": "#FDECEC",
        "DANGER_BTN_FG": "#C0392B",
        "DANGER_BTN_BD": "#E8A0A0",
        "DANGER_BTN_HOVER": "#FAD4D4",
        "PRIMARY_DISABLED_BG": "#C5D9D7",
        "PRIMARY_DISABLED_FG": "#6A8588",
        "SCROLL": "#B5CBC9",
        "SCROLL_HOVER": "#95B3B0",
        "CHECK_BD": "#9BB8B5",
        "TOOLTIP_BG": "#F2F7F6",
        "VERSION": "#7A9498",
        "BADGE_OK_BG": "#E5F3F0",
        "BADGE_OK_FG": "#007D80",
        "BADGE_WARN_BG": "#FFF5D8",
        "BADGE_WARN_FG": "#BA7200",
        "BADGE_BAD_BG": "#FDECEC",
        "BADGE_BAD_FG": "#C0392B",
        "BADGE_INFO_BG": "#E1F0F3",
        "BADGE_INFO_FG": "#0B4262",
    },
    # Evidlane dark: 深蓝绿底 / 表面略亮于底 / 青绿可操作
    "dark": {
        "BG": "#101B21",
        "SIDEBAR": "#0E181D",
        "CARD": "#17272C",
        "CARD_HOVER": "#1C3036",
        "SURFACE": "#17272C",
        "BORDER": "#295D5A",
        "TEXT": "#E9F9F7",
        "MUTED": "#C1DCDA",
        "ACCENT": "#67DDD3",
        "ACCENT_HOVER": "#8BE9DC",
        "ACCENT_SOFT": "#173C3D",
        "ON_ACCENT": "#071F2E",
        "BLUE": "#67DDD3",
        "WARN": "#F7C75C",
        "DANGER": "#FF8A8A",
        "NAV_MUTED": "#9BB5B2",
        "NAV_ACTIVE_BG": "#173C3D",
        "BANNER_OK_BG": "#153536",
        "BANNER_OK_BD": "#295D5A",
        "BANNER_WARN_BG": "#49370B",
        "BANNER_WARN_BD": "#8A6A20",
        "BANNER_BAD_BG": "#3A1A1C",
        "BANNER_BAD_BD": "#6B2B2F",
        "DANGER_BTN_BG": "#3A1A1C",
        "DANGER_BTN_FG": "#FF8A8A",
        "DANGER_BTN_BD": "#6B2B2F",
        "DANGER_BTN_HOVER": "#4A2226",
        "PRIMARY_DISABLED_BG": "#243836",
        "PRIMARY_DISABLED_FG": "#6B7A78",
        "SCROLL": "#295D5A",
        "SCROLL_HOVER": "#3A7570",
        "CHECK_BD": "#3A6562",
        "TOOLTIP_BG": "#1C3036",
        "VERSION": "#6A8588",
        "BADGE_OK_BG": "#153536",
        "BADGE_OK_FG": "#67DDD3",
        "BADGE_WARN_BG": "#49370B",
        "BADGE_WARN_FG": "#F7C75C",
        "BADGE_BAD_BG": "#3A1A1C",
        "BADGE_BAD_FG": "#FF8A8A",
        "BADGE_INFO_BG": "#173938",
        "BADGE_INFO_FG": "#A4E0DD",
    },
}


def _qss(p):
    return """
QWidget {
    background: %(BG)s;
    color: %(TEXT)s;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
}
QMainWindow { background: %(BG)s; }

#Sidebar { background: %(SIDEBAR)s; border-right: 1px solid %(BORDER)s; }
#BrandTitle { font-size: 15px; font-weight: 700; color: %(TEXT)s; background: transparent; }
#BrandSub { font-size: 11px; color: %(MUTED)s; background: transparent; }
#BrandLogo {
    background: %(CARD)s;
    border: 1px solid %(BORDER)s;
    border-radius: 12px;
    font-size: 19px;
    color: %(ACCENT)s;
}
#NavBtn {
    text-align: left;
    padding: 9px 12px;
    border: none;
    border-radius: 9px;
    color: %(NAV_MUTED)s;
    background: transparent;
    font-size: 13px;
    min-height: 22px;
}
#NavBtn:hover { background: %(CARD_HOVER)s; color: %(TEXT)s; }
#NavBtn:checked { background: %(NAV_ACTIVE_BG)s; color: %(ACCENT)s; font-weight: 600; }
#Version { color: %(VERSION)s; font-size: 11px; background: transparent; }

#TopBar { background: transparent; }
#PageTitle { font-size: 20px; font-weight: 700; background: transparent; }
#PageHint { color: %(MUTED)s; font-size: 12px; background: transparent; }

#Card {
    background: %(CARD)s;
    border: 1px solid %(BORDER)s;
    border-radius: 12px;
}
#CardTitle {
    color: %(MUTED)s;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
#BigNum { font-size: 22px; font-weight: 700; color: %(TEXT)s; background: transparent; }
#TileSub { color: %(MUTED)s; font-size: 11px; background: transparent; }

#PrimaryBtn {
    background: %(ACCENT)s;
    color: %(ON_ACCENT)s;
    border: none;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 13px;
    min-height: 32px;
}
#PrimaryBtn:hover { background: %(ACCENT_HOVER)s; }
#PrimaryBtn:disabled { background: %(PRIMARY_DISABLED_BG)s; color: %(PRIMARY_DISABLED_FG)s; }

#GhostBtn {
    background: %(CARD_HOVER)s;
    color: %(TEXT)s;
    border: 1px solid %(BORDER)s;
    border-radius: 9px;
    padding: 8px 12px;
    min-height: 32px;
}
#GhostBtn:hover { background: %(ACCENT_SOFT)s; }

#DangerBtn {
    background: %(DANGER_BTN_BG)s;
    color: %(DANGER_BTN_FG)s;
    border: 1px solid %(DANGER_BTN_BD)s;
    border-radius: 9px;
    padding: 8px 12px;
    min-height: 32px;
}
#DangerBtn:hover { background: %(DANGER_BTN_HOVER)s; }

#BannerOk { background: %(BANNER_OK_BG)s; border: 1px solid %(BANNER_OK_BD)s; border-radius: 12px; }
#BannerWarn { background: %(BANNER_WARN_BG)s; border: 1px solid %(BANNER_WARN_BD)s; border-radius: 12px; }
#BannerBad { background: %(BANNER_BAD_BG)s; border: 1px solid %(BANNER_BAD_BD)s; border-radius: 12px; }
#BannerTitle { font-size: 15px; font-weight: 700; background: transparent; }
#BannerSub { font-size: 12px; color: %(MUTED)s; background: transparent; }

#ChromeBar {
    background: %(ACCENT_SOFT)s;
    border: 1px solid %(BORDER)s;
    border-radius: 10px;
}
#ChromeBarTitle { font-size: 13px; font-weight: 600; background: transparent; }
#ChromeBarLink {
    color: %(BLUE)s;
    background: transparent;
    text-decoration: underline;
}

/* 与 Card 同色：不再用更深的「黑块」嵌套（含 viewport，避免 Qt 默认黑底） */
#Log, #Log QWidget, QPlainTextEdit#Log, QPlainTextEdit#Log > QWidget {
    background: %(SURFACE)s;
    border: 1px solid %(BORDER)s;
    border-radius: 9px;
    color: %(MUTED)s;
    font-family: Consolas, "Courier New";
    font-size: 12px;
    padding: 6px;
}
#RuleEditor, #RuleEditor QWidget {
    background: %(SURFACE)s;
    border: 1px solid %(BORDER)s;
    border-radius: 9px;
    color: %(TEXT)s;
    font-family: Consolas, "Courier New";
    font-size: 12px;
    padding: 8px;
}
#RuleEditor:focus { border-color: %(ACCENT)s; }

QTableWidget, QTableView {
    background: %(SURFACE)s;
    border: 1px solid %(BORDER)s;
    border-radius: 9px;
    gridline-color: %(BORDER)s;
    selection-background-color: %(ACCENT_SOFT)s;
    selection-color: %(ACCENT)s;
    alternate-background-color: %(CARD_HOVER)s;
}
QTableWidget QTableCornerButton::section {
    background: %(CARD_HOVER)s;
    border: none;
}
QTableWidget::item { padding: 6px; }
QHeaderView::section {
    background: %(CARD_HOVER)s;
    color: %(MUTED)s;
    border: none;
    border-bottom: 1px solid %(BORDER)s;
    padding: 8px;
    font-weight: 600;
}

QLineEdit, QSpinBox, QComboBox {
    background: %(SURFACE)s;
    border: 1px solid %(BORDER)s;
    border-radius: 8px;
    padding: 7px 10px;
    color: %(TEXT)s;
    min-height: 20px;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: %(ACCENT)s; }
QComboBox QAbstractItemView {
    background: %(CARD)s;
    border: 1px solid %(BORDER)s;
    selection-background-color: %(ACCENT_SOFT)s;
    selection-color: %(ACCENT)s;
}

QCheckBox {
    spacing: 10px;
    background: transparent;
    min-height: 28px;
    padding: 2px 0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid %(CHECK_BD)s;
    background: %(SURFACE)s;
}
QCheckBox::indicator:checked {
    background: %(ACCENT)s;
    border-color: %(ACCENT)s;
    image: url("%(CHECK_ICON)s");
}
QCheckBox::indicator:unchecked {
    background: %(SURFACE)s;
    border: 1px solid %(CHECK_BD)s;
    image: none;
}

QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: %(SCROLL)s; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: %(SCROLL_HOVER)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 10px; background: transparent; }
QScrollBar::handle:horizontal { background: %(SCROLL)s; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QToolTip {
    background: %(TOOLTIP_BG)s;
    color: %(TEXT)s;
    border: 1px solid %(BORDER)s;
    padding: 5px 8px;
}
QLabel { background: transparent; }
""" % p


def badge_colors(level):
    """Badge 用的 (bg, fg)，随当前主题。"""
    mapping = {
        "ok": (BADGE_OK_BG, BADGE_OK_FG),
        "warn": (BADGE_WARN_BG, BADGE_WARN_FG),
        "bad": (BADGE_BAD_BG, BADGE_BAD_FG),
        "info": (BADGE_INFO_BG, BADGE_INFO_FG),
    }
    return mapping.get(level, mapping["info"])


def _write_check_icon(fg_hex, mode):
    """生成带 ✓ 的小图标，供 QCheckBox::indicator:checked 使用。"""
    import os
    from PyQt5.QtCore import QPointF, Qt
    from PyQt5.QtGui import QColor, QImage, QPainter, QPen

    from core import paths

    folder = os.path.join(paths.DATA_DIR, "theme")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "check_%s.png" % mode)
    img = QImage(18, 18, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(fg_hex))
    pen.setWidthF(2.2)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.drawLine(QPointF(4.2, 9.2), QPointF(7.4, 12.4))
    painter.drawLine(QPointF(7.4, 12.4), QPointF(13.6, 5.4))
    painter.end()
    img.save(out)
    # Windows QSS 对 image:url 更稳妥的写法
    return "file:///" + out.replace("\\", "/")


def apply(app_or_widget, mode="dark"):
    """应用主题到 QApplication（或任意可 setStyleSheet 的对象），并刷新模块级颜色。"""
    global MODE, BG, SIDEBAR, CARD, CARD_HOVER, SURFACE, BORDER, TEXT, MUTED
    global ACCENT, ACCENT_HOVER, ACCENT_SOFT, BLUE, WARN, DANGER, ON_ACCENT, QSS
    global BADGE_OK_BG, BADGE_OK_FG, BADGE_WARN_BG, BADGE_WARN_FG
    global BADGE_BAD_BG, BADGE_BAD_FG, BADGE_INFO_BG, BADGE_INFO_FG

    mode = "light" if str(mode).lower() == "light" else "dark"
    p = dict(PALETTES[mode])
    MODE = mode
    BG, SIDEBAR, CARD = p["BG"], p["SIDEBAR"], p["CARD"]
    CARD_HOVER, SURFACE, BORDER = p["CARD_HOVER"], p["SURFACE"], p["BORDER"]
    TEXT, MUTED = p["TEXT"], p["MUTED"]
    ACCENT, ACCENT_HOVER = p["ACCENT"], p["ACCENT_HOVER"]
    ACCENT_SOFT, ON_ACCENT = p["ACCENT_SOFT"], p["ON_ACCENT"]
    BLUE, WARN, DANGER = p["BLUE"], p["WARN"], p["DANGER"]
    BADGE_OK_BG, BADGE_OK_FG = p["BADGE_OK_BG"], p["BADGE_OK_FG"]
    BADGE_WARN_BG, BADGE_WARN_FG = p["BADGE_WARN_BG"], p["BADGE_WARN_FG"]
    BADGE_BAD_BG, BADGE_BAD_FG = p["BADGE_BAD_BG"], p["BADGE_BAD_FG"]
    BADGE_INFO_BG, BADGE_INFO_FG = p["BADGE_INFO_BG"], p["BADGE_INFO_FG"]
    try:
        p["CHECK_ICON"] = _write_check_icon(p["ON_ACCENT"], mode)
    except Exception:
        p["CHECK_ICON"] = ""
    QSS = _qss(p)
    if app_or_widget is not None:
        app_or_widget.setStyleSheet(QSS)
    return QSS


# 启动默认暗色（main 会再按 settings 覆盖）
apply(None, "dark")
