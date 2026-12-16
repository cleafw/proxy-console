# -*- coding: utf-8 -*-
"""配色与全局 QSS（深色卡片风）。"""

BG = "#0F1216"
SIDEBAR = "#12171D"
CARD = "#161B22"
CARD_HOVER = "#1A212A"
BORDER = "#232B35"
TEXT = "#E6EDF3"
MUTED = "#8B98A5"
ACCENT = "#2EE6A8"
ACCENT_HOVER = "#4CF0BC"
BLUE = "#4C8DFF"
WARN = "#F5A524"
DANGER = "#FF5C5C"

QSS = """
QWidget {
    background: %(BG)s;
    color: %(TEXT)s;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
}
QMainWindow { background: %(BG)s; }

#Sidebar { background: %(SIDEBAR)s; border-right: 1px solid %(BORDER)s; }
#BrandTitle { font-size: 15px; font-weight: 700; color: %(TEXT)s; }
#BrandSub { font-size: 11px; color: %(MUTED)s; }
#BrandLogo {
    background: %(CARD)s;
    border: 1px solid %(BORDER)s;
    border-radius: 12px;
    font-size: 19px;
}
#NavBtn {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 9px;
    color: #9AA7B4;
    background: transparent;
    font-size: 13px;
}
#NavBtn:hover { background: %(CARD_HOVER)s; color: %(TEXT)s; }
#NavBtn:checked { background: #133027; color: %(ACCENT)s; font-weight: 600; }
#Version { color: #5E6B78; font-size: 11px; }

#TopBar { background: %(BG)s; }
#PageTitle { font-size: 20px; font-weight: 700; }
#PageHint { color: %(MUTED)s; font-size: 12px; }

#Card { background: %(CARD)s; border: 1px solid %(BORDER)s; border-radius: 12px; }
#CardTitle { color: %(MUTED)s; font-size: 12px; font-weight: 600; }
#BigNum { font-size: 22px; font-weight: 700; color: %(TEXT)s; }
#TileSub { color: %(MUTED)s; font-size: 11px; }

#PrimaryBtn {
    background: %(ACCENT)s;
    color: #06110D;
    border: none;
    border-radius: 10px;
    padding: 12px 22px;
    font-weight: 700;
    font-size: 14px;
}
#PrimaryBtn:hover { background: %(ACCENT_HOVER)s; }
#PrimaryBtn:disabled { background: #24322C; color: #6B7A73; }

#GhostBtn {
    background: %(CARD_HOVER)s;
    color: #C9D4DF;
    border: 1px solid #2A333E;
    border-radius: 9px;
    padding: 8px 14px;
}
#GhostBtn:hover { background: #26303B; }

#DangerBtn {
    background: #2A1518;
    color: #FF8A8A;
    border: 1px solid #5A262B;
    border-radius: 9px;
    padding: 8px 14px;
}
#DangerBtn:hover { background: #361A1E; }

#BannerOk { background: #0F2A20; border: 1px solid #1E5C42; border-radius: 12px; }
#BannerWarn { background: #2B2311; border: 1px solid #6B5520; border-radius: 12px; }
#BannerBad { background: #2A1416; border: 1px solid #6B2B2F; border-radius: 12px; }
#BannerTitle { font-size: 15px; font-weight: 700; }
#BannerSub { font-size: 12px; color: %(MUTED)s; }

#Log {
    background: #0B0F13;
    border: 1px solid #1E252E;
    border-radius: 9px;
    color: #9FB0C0;
    font-family: Consolas, "Courier New";
    font-size: 12px;
    padding: 6px;
}
#RuleEditor {
    background: #0E1318;
    border: 1px solid #2A333E;
    border-radius: 9px;
    color: %(TEXT)s;
    font-family: Consolas, "Courier New";
    font-size: 12px;
    padding: 8px;
}
#RuleEditor:focus { border-color: %(ACCENT)s; }

QTableWidget {
    background: #12171D;
    border: 1px solid %(BORDER)s;
    border-radius: 9px;
    gridline-color: #1C242D;
    selection-background-color: #133027;
    selection-color: %(ACCENT)s;
}
QTableWidget::item { padding: 6px; }
QHeaderView::section {
    background: #171E26;
    color: %(MUTED)s;
    border: none;
    border-bottom: 1px solid %(BORDER)s;
    padding: 8px;
    font-weight: 600;
}

QLineEdit, QSpinBox, QComboBox {
    background: #0E1318;
    border: 1px solid #2A333E;
    border-radius: 8px;
    padding: 7px 10px;
    color: %(TEXT)s;
    min-height: 18px;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: %(ACCENT)s; }
QComboBox QAbstractItemView {
    background: #141A21;
    border: 1px solid %(BORDER)s;
    selection-background-color: #133027;
    selection-color: %(ACCENT)s;
}

QCheckBox { spacing: 8px; }
QCheckBox::indicator {
    width: 18px; height: 18px;
    border-radius: 5px;
    border: 1px solid #3A4652;
    background: #0E1318;
}
QCheckBox::indicator:checked { background: %(ACCENT)s; border-color: %(ACCENT)s; }

QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #2A333E; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #38434F; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 10px; background: transparent; }
QScrollBar::handle:horizontal { background: #2A333E; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QToolTip { background: #1B222B; color: %(TEXT)s; border: 1px solid #2A333E; padding: 5px 8px; }
""" % {
    "BG": BG, "SIDEBAR": SIDEBAR, "CARD": CARD, "CARD_HOVER": CARD_HOVER,
    "BORDER": BORDER, "TEXT": TEXT, "MUTED": MUTED,
    "ACCENT": ACCENT, "ACCENT_HOVER": ACCENT_HOVER,
}