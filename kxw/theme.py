"""深色科技蓝主题：调色板 + 全局 QSS。"""

from __future__ import annotations

BG = "#070B14"
BG_DEEP = "#050912"
SIDEBAR = "#080E1A"
PANEL = "#0C1524"
CARD = "#0F1A2A"
CARD_HOVER = "#14243A"
BORDER = "#1B2A42"
BORDER_SOFT = "#152135"
ACCENT = "#2E7BFF"
ACCENT_LIGHT = "#46C8FF"
TEXT = "#E9F0FA"
TEXT_DIM = "#A8B9D0"
MUTED = "#7488A6"
OK = "#22C55E"
WARN = "#F5A524"
ERR = "#F05252"
PURPLE = "#8B5CF6"

SOURCE_COLORS = {
    "winget": "#2E7BFF",
    "msstore": "#12B8FF",
    "choco": "#8B5CF6",
    "scoop": "#22C55E",
}


def qss() -> str:
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Noto Sans CJK SC", sans-serif;
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-size: 13px;
}}
QMainWindow, QWidget#Root {{
    background: {BG};
}}
QWidget#Sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {BORDER_SOFT};
}}
QWidget#TopBar {{
    background: {BG};
    border-bottom: 1px solid {BORDER_SOFT};
}}
QLabel#Brand {{
    color: #FFFFFF;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#BrandSub {{
    color: {MUTED};
    font-size: 10px;
    letter-spacing: 2px;
}}
QLabel#PageTitle {{
    color: #FFFFFF;
    font-size: 19px;
    font-weight: 700;
}}
QLabel#SectionTitle {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Dim {{ color: {TEXT_DIM}; }}
QLabel#CardName {{
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}}
QLabel#CardId {{
    color: {MUTED};
    font-size: 11px;
}}
QLabel#DetailName {{
    color: #FFFFFF;
    font-size: 24px;
    font-weight: 700;
}}
QLabel#DetailDesc {{
    color: {TEXT_DIM};
    font-size: 13px;
    line-height: 20px;
}}
QLabel#Stat {{ color: {TEXT}; font-size: 14px; font-weight: 600; }}

QPushButton {{
    background: transparent;
    border: none;
    color: {TEXT_DIM};
}}
QPushButton#NavBtn {{
    text-align: left;
    padding: 11px 14px;
    border-radius: 10px;
    color: {TEXT_DIM};
    font-size: 13px;
}}
QPushButton#NavBtn:hover {{
    background: #101B2D;
    color: #E4EEFB;
}}
QPushButton#NavBtn:checked {{
    background: rgba(46, 123, 255, 0.16);
    color: #FFFFFF;
    font-weight: 600;
    border: 1px solid rgba(46, 123, 255, 0.45);
}}
QPushButton[role="primary"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2E7BFF, stop:1 #1D5AD8);
    color: #FFFFFF;
    border: 1px solid #3E88FF;
    border-radius: 10px;
    padding: 9px 20px;
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4A8DFF, stop:1 #2568E8);
}}
QPushButton[role="primary"]:disabled {{
    background: #16233A;
    color: {MUTED};
    border: 1px solid {BORDER};
}}
QPushButton[role="ghost"] {{
    background: #111E33;
    border: 1px solid {BORDER};
    border-radius: 10px;
    color: #C7D6EA;
    padding: 9px 16px;
}}
QPushButton[role="ghost"]:hover {{
    background: #16273F;
    border: 1px solid #2E7BFF;
    color: #FFFFFF;
}}
QPushButton[role="ghost"]:disabled {{ color: #4C5C74; border-color: {BORDER_SOFT}; }}
QPushButton[role="danger"] {{
    background: rgba(240, 82, 82, 0.12);
    border: 1px solid rgba(240, 82, 82, 0.5);
    color: #FF9C9C;
    border-radius: 10px;
    padding: 7px 14px;
}}
QPushButton[role="danger"]:hover {{ background: rgba(240, 82, 82, 0.22); }}
QPushButton[role="chip"] {{
    background: #0E1A2B;
    border: 1px solid {BORDER};
    border-radius: 14px;
    padding: 5px 14px;
    color: {TEXT_DIM};
    font-size: 12px;
}}
QPushButton[role="chip"]:hover {{ border-color: #2E7BFF; color: #FFFFFF; }}
QPushButton[role="chip"]:checked {{
    background: rgba(46, 123, 255, 0.2);
    border: 1px solid #2E7BFF;
    color: #FFFFFF;
}}
QPushButton#LinkBtn {{
    color: {ACCENT_LIGHT};
    text-align: left;
    padding: 2px 0;
    font-size: 12px;
}}
QPushButton#LinkBtn:hover {{ color: #8FE0FF; }}

QFrame#SearchBox {{
    background: #0C1626;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#SearchBox[focused="true"] {{
    border: 1px solid {ACCENT};
    background: #0E1B2E;
}}
QLineEdit {{
    background: transparent;
    border: none;
    color: #FFFFFF;
    font-size: 13px;
    selection-background-color: rgba(46, 123, 255, 0.45);
}}
QLineEdit#SearchInput {{ padding: 2px 0; }}
QLineEdit::placeholder {{ color: #566A85; }}

QFrame[card="true"] {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame[card="true"]:hover {{
    background: {CARD_HOVER};
    border: 1px solid rgba(46, 123, 255, 0.7);
}}
QFrame#PkgCard:hover {{ }}
QFrame[card="flat"] {{
    background: {PANEL};
    border: 1px solid {BORDER_SOFT};
    border-radius: 12px;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollArea > QWidget#qt_scrollarea_viewport {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px 2px 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #1E2F49;
    border-radius: 4px;
    min-height: 36px;
}}
QScrollBar::handle:vertical:hover {{ background: #2C4570; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: #1E2F49; border-radius: 4px; min-width: 36px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QProgressBar {{
    background: #0C1828;
    border: none;
    border-radius: 5px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2E7BFF, stop:1 #46D9FF);
    border-radius: 5px;
}}
QProgressBar[state="failed"]::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #B91C1C, stop:1 #F05252);
}}
QProgressBar[state="success"]::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #16A34A, stop:1 #22C55E);
}}

QTextEdit#LogView, QPlainTextEdit#LogView {{
    background: #060C16;
    border: 1px solid {BORDER_SOFT};
    border-radius: 10px;
    color: #9FB6D6;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
    padding: 8px;
}}

QTableWidget {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
    gridline-color: transparent;
    color: {TEXT_DIM};
    selection-background-color: rgba(46, 123, 255, 0.25);
    selection-color: #FFFFFF;
}}
QTableWidget::item {{
    border-bottom: 1px solid {BORDER_SOFT};
    padding: 8px 10px;
}}
QHeaderView::section {{
    background: #0B1424;
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 10px;
    font-size: 12px;
    font-weight: 600;
}}
QTableCornerButton::section {{ background: #0B1424; border: none; }}

QCheckBox {{ color: {TEXT_DIM}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 34px;
    height: 18px;
    border-radius: 9px;
    background: #1A2A40;
    border: 1px solid {BORDER};
}}
QCheckBox::indicator:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2E7BFF, stop:1 #46C8FF);
    border: 1px solid #3E88FF;
}}

QToolTip {{
    background: #101C2E;
    color: {TEXT};
    border: 1px solid {ACCENT};
    border-radius: 6px;
    padding: 6px 8px;
}}
QDialog {{ background: {BG}; }}
QMessageBox {{ background: {PANEL}; }}
QMenu {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(46, 123, 255, 0.25); }}
"""