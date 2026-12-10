"""通用 UI 组件：卡片、网格、标签、诊断面板、Toast。"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QCursor, QFont, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..icons import IconProvider, letter_pixmap
from ..models import Package
from ..search import SourceReport
from ..theme import ACCENT, BORDER, ERR, MUTED, OK, SOURCE_COLORS, TEXT_DIM, WARN
from ..utils import short_text

SOURCE_LABELS = {
    "winget": "WinGet",
    "msstore": "Microsoft Store",
    "choco": "Chocolatey",
    "scoop": "Scoop",
}


def rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


class Pill(QLabel):
    def __init__(self, text: str, color: str = ACCENT, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        self.setStyleSheet(
            "QLabel {"
            f"color: {color};"
            f"background: {rgba(color, 0.14)};"
            f"border: 1px solid {rgba(color, 0.42)};"
            "border-radius: 9px; padding: 2px 9px; font-size: 11px;"
            "}"
        )


class SourcePill(Pill):
    def __init__(self, source: str, parent=None):
        super().__init__(SOURCE_LABELS.get(source, source), SOURCE_COLORS.get(source, ACCENT), parent)


class Chip(QPushButton):
    def __init__(self, text: str, checked: bool = False, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setProperty("role", "chip")


class PackageCard(QFrame):
    clicked = Signal(object)

    def __init__(self, pkg: Package, icons: IconProvider, parent=None):
        super().__init__(parent)
        self.pkg = pkg
        self._icons = icons
        self.setProperty("card", "true")
        self.setObjectName("PkgCard")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMinimumSize(QSize(272, 148))
        self.setFixedHeight(152)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{pkg.name}\n{pkg.id}")
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 13, 16, 11)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(11)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(44, 44)
        self._set_icon()
        top.addWidget(self.icon_label, 0, Qt.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        name = QLabel(self.pkg.name, self)
        name.setObjectName("CardName")
        name.setText(
            name.fontMetrics().elidedText(self.pkg.name, Qt.ElideRight, 200)
        )
        name.setToolTip(self.pkg.name)
        text_col.addWidget(name)
        ident = QLabel(self.pkg.id, self)
        ident.setObjectName("CardId")
        ident.setText(ident.fontMetrics().elidedText(self.pkg.id, Qt.ElideMiddle, 200))
        text_col.addWidget(ident)
        top.addLayout(text_col, 1)
        root.addLayout(top)

        desc = QLabel(short_text(self.pkg.description or "暂无简介，点击查看详情", 38), self)
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        desc.setFixedHeight(36)
        desc.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        root.addWidget(desc)

        bottom = QHBoxLayout()
        bottom.setSpacing(7)
        bottom.addWidget(SourcePill(self.pkg.source, self))
        bottom.addWidget(Pill(self.pkg.category or "其他", "#5A7CA8", self))
        bottom.addStretch(1)
        if self.pkg.version:
            version = QLabel("v" + self.pkg.version, self)
            version.setObjectName("CardId")
            bottom.addWidget(version)
        arrow = QLabel("›", self)
        arrow.setStyleSheet(f"color: {MUTED}; font-size: 15px;")
        bottom.addWidget(arrow)
        root.addLayout(bottom)

    def _set_icon(self) -> None:
        pix = self._icons.cached(self.pkg) if self._icons else None
        if pix is None or pix.isNull():
            pix = letter_pixmap(self.pkg, 88)
        self.icon_label.setPixmap(
            pix.scaled(44, 44, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        )

    def refresh_icon(self, key: str) -> None:
        if key == self.pkg.key:
            self._set_icon()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.pkg)
        super().mouseReleaseEvent(event)


class CardGrid(QWidget):
    """自适应列数的卡片网格，支持增量追加（流式搜索结果）。"""

    card_clicked = Signal(object)
    CARD_MIN_WIDTH = 300
    GAP = 14

    def __init__(self, icons: IconProvider, parent=None):
        super().__init__(parent)
        self._icons = icons
        self._cards: list[PackageCard] = []
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(self.GAP)
        self._grid.setVerticalSpacing(self.GAP)
        self._grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._columns = 0

    def clear(self) -> None:
        for card in self._cards:
            self._grid.removeWidget(card)
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        self._columns = 0

    def set_packages(self, packages: list[Package]) -> None:
        self.clear()
        self.append(packages)

    def append(self, packages: list[Package]) -> None:
        if not packages:
            return
        for pkg in packages:
            card = PackageCard(pkg, self._icons, self)
            card.clicked.connect(self.card_clicked.emit)
            self._cards.append(card)
            if pkg.icon_url and self._icons:
                self._icons.request(pkg)
        self._relayout()

    def count(self) -> int:
        return len(self._cards)

    def _columns_for_width(self, width: int) -> int:
        return max(1, min(6, (max(width, self.CARD_MIN_WIDTH) + self.GAP) //
                          (self.CARD_MIN_WIDTH + self.GAP)))

    def _relayout(self) -> None:
        columns = self._columns_for_width(self.width())
        self._columns = columns
        for index, card in enumerate(self._cards):
            self._grid.addWidget(card, index // columns, index % columns)
        total = max(columns, self._grid.columnCount())
        for col in range(total):
            self._grid.setColumnStretch(col, 1 if col < columns else 0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._columns_for_width(self.width()) != self._columns:
            self._relayout()


class EmptyState(QWidget):
    def __init__(self, glyph: str, title: str, subtitle: str = "", action: str = "", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 60, 0, 40)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        icon = QLabel(glyph, self)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet(f"color: {rgba(ACCENT, 0.85)}; font-size: 40px;")
        layout.addWidget(icon)
        heading = QLabel(title, self)
        heading.setAlignment(Qt.AlignCenter)
        heading.setStyleSheet("color: #D9E5F5; font-size: 15px; font-weight: 600;")
        layout.addWidget(heading)
        if subtitle:
            note = QLabel(subtitle, self)
            note.setAlignment(Qt.AlignCenter)
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
            layout.addWidget(note)
        self.button = QPushButton(action, self) if action else None
        if self.button is not None:
            self.button.setProperty("role", "ghost")
            self.button.setCursor(QCursor(Qt.PointingHandCursor))
            wrapper = QHBoxLayout()
            wrapper.addStretch(1)
            wrapper.addWidget(self.button)
            wrapper.addStretch(1)
            layout.addLayout(wrapper)


class DiagnosticsPanel(QFrame):
    """搜索失败时的逐源诊断。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("card", "flat")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(18, 14, 18, 16)
        self._layout.setSpacing(8)
        title = QLabel("搜索诊断", self)
        title.setObjectName("SectionTitle")
        self._layout.addWidget(title)
        self._hint = QLabel("", self)
        self._hint.setWordWrap(True)
        self._hint.setObjectName("Muted")
        self._layout.addWidget(self._hint)
        self._rows_box = QVBoxLayout()
        self._rows_box.setSpacing(6)
        self._layout.addLayout(self._rows_box)
        self._rows: list[QWidget] = []

    def _clear_rows(self) -> None:
        while self._rows_box.count():
            item = self._rows_box.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()

    def set_reports(self, reports: list[SourceReport], total: int) -> None:
        self._clear_rows()
        if total > 0:
            self._hint.setText("结果已返回。若缺少某个来源，请检查该来源在「软件源」页的状态。")
        else:
            self._hint.setText(
                "所有来源都没有返回结果，常见原因：关键词过窄、软件源未安装或网络被拦截。"
                "可尝试改用包 ID 搜索，或到「软件源」页重新检测。"
            )
        for report in sorted(reports, key=lambda r: r.key):
            row = QWidget(self)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(10)
            dot = QLabel("●", row)
            color = OK if report.ok and report.count else (WARN if report.ok else ERR)
            dot.setStyleSheet(f"color: {color}; font-size: 10px;")
            row_layout.addWidget(dot, 0)
            name = QLabel(SOURCE_LABELS.get(report.key, report.key), row)
            name.setFixedWidth(120)
            name.setStyleSheet("color: #D6E3F4; font-size: 12px;")
            row_layout.addWidget(name)
            detail = QLabel(report.message + (f" · {report.count} 项" if report.ok else ""), row)
            detail.setWordWrap(True)
            detail.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
            row_layout.addWidget(detail, 1)
            self._rows_box.addWidget(row)
            self._rows.append(row)


class ScrollColumn(QScrollArea):
    """竖排内容容器，内部自动换行 + 自适应宽度。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._inner = QWidget()
        self.body = QVBoxLayout(self._inner)
        self.body.setContentsMargins(0, 0, 6, 18)
        self.body.setSpacing(16)
        self.setWidget(self._inner)

    def add(self, widget: QWidget) -> None:
        self.body.addWidget(widget)


def toast(parent: QWidget, text: str, kind: str = "info", duration: int = 2400) -> None:
    """右下角浮层提示。"""
    colors = {"info": ACCENT, "ok": OK, "warn": WARN, "error": ERR}
    color = colors.get(kind, ACCENT)
    label = QLabel(text, parent)
    label.setStyleSheet(
        "QLabel {"
        f"background: rgba(12, 22, 36, 0.96); color: #EAF2FF;"
        f"border: 1px solid {rgba(color, 0.65)}; border-left: 3px solid {color};"
        "border-radius: 10px; padding: 10px 18px; font-size: 12px;"
        "}"
    )
    label.adjustSize()
    effect = QGraphicsOpacityEffect(label)
    label.setGraphicsEffect(effect)
    effect.setOpacity(0.0)
    label.show()
    label.raise_()

    def reposition() -> None:
        if not parent:
            return
        x = max(16, parent.width() - label.width() - 28)
        y = max(16, parent.height() - label.height() - 30)
        label.move(QPoint(x, y))

    reposition()
    anim = QPropertyAnimation(effect, b"opacity", label)
    anim.setDuration(180)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.start(QPropertyAnimation.DeleteWhenStopped)
    label._anim = anim  # 防止被回收

    def fade_out() -> None:
        out = QPropertyAnimation(effect, b"opacity", label)
        out.setDuration(260)
        out.setStartValue(1.0)
        out.setEndValue(0.0)
        out.setEasingCurve(QEasingCurve.InCubic)
        out.finished.connect(label.deleteLater)
        out.start(QPropertyAnimation.DeleteWhenStopped)
        label._out = out

    QTimer.singleShot(duration, fade_out)