"""软件源管理页：状态检测、启用开关、安装指引。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..async_utils import run_async
from ..sources.base import SourceBase
from ..theme import ACCENT, ERR, MUTED, OK, WARN
from .context import AppContext
from .widgets import Pill, toast, rgba

_STATE_STYLE = {
    "ready": ("可用", OK),
    "degraded": ("受限", WARN),
    "missing": ("未安装", ERR),
}


class SourceCard(QFrame):
    def __init__(self, ctx: AppContext, source: SourceBase, on_toggle, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.source = source
        self.setProperty("card", "true")
        self.setMinimumHeight(150)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(12)
        badge = QLabel(source.glyph or source.label[:1].upper(), self)
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            "QLabel {"
            f"background: {rgba(source.accent, 0.16)};"
            f"color: {source.accent};"
            f"border: 1px solid {rgba(source.accent, 0.5)};"
            "border-radius: 10px; font-size: 16px; font-weight: 700;"
            "}"
        )
        top.addWidget(badge)

        name_col = QVBoxLayout()
        name_col.setSpacing(2)
        name = QLabel(source.label, self)
        name.setObjectName("CardName")
        name_col.addWidget(name)
        desc = QLabel(source.description, self)
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        name_col.addWidget(desc)
        top.addLayout(name_col, 1)

        self.state_pill = Pill("检测中", MUTED, self)
        top.addWidget(self.state_pill, 0, Qt.AlignTop)

        self.toggle = QCheckBox("参与搜索", self)
        self.toggle.setChecked(ctx.settings.is_source_enabled(source.key))
        self.toggle.setCursor(QCursor(Qt.PointingHandCursor))
        self.toggle.toggled.connect(lambda checked: on_toggle(source.key, checked))
        top.addWidget(self.toggle, 0, Qt.AlignTop)
        layout.addLayout(top)

        self.message = QLabel("正在检测…", self)
        self.message.setWordWrap(True)
        self.message.setStyleSheet(
            f"color: {MUTED}; font-size: 12px; background: #0A1320;"
            "border: 1px solid #152135; border-radius: 8px; padding: 8px 10px;"
        )
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.message)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.detect_btn = QPushButton("重新检测", self)
        self.detect_btn.setProperty("role", "ghost")
        self.detect_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.detect_btn.clicked.connect(self.detect)
        actions.addWidget(self.detect_btn)
        self.copy_btn = QPushButton("复制安装命令", self)
        self.copy_btn.setProperty("role", "ghost")
        self.copy_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_btn.clicked.connect(self._copy_hint)
        actions.addWidget(self.copy_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

    def detect(self) -> None:
        self.state_pill.setText("检测中")
        self.state_pill.set_color(MUTED)
        self.message.setText("正在检测本机环境…")
        run_async(self.source.refresh_status, self._apply, self._failed)

    def _failed(self, message: str) -> None:
        self.state_pill.setText("异常")
        self.state_pill.set_color(ERR)
        self.message.setText(message)

    def _apply(self, result) -> None:
        state, message = result
        label, color = _STATE_STYLE.get(state, ("未知", MUTED))
        self.state_pill.setText(label)
        self.state_pill.set_color(color)
        self.message.setText(message)

    def _copy_hint(self) -> None:
        if not self.source.install_hint:
            toast(self.window(), "该来源无需额外安装命令", "warn")
            return
        QApplication.clipboard().setText(self.source.install_hint)
        toast(self.window(), f"已复制 {self.source.label} 安装命令", "ok")


class SourcesPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.cards: dict[str, SourceCard] = {}
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 22, 12)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("软件源管理", self)
        title.setObjectName("PageTitle")
        head.addWidget(title)
        self.summary = QLabel("", self)
        self.summary.setObjectName("Muted")
        head.addWidget(self.summary, 0, Qt.AlignBottom)
        head.addStretch(1)
        detect_all = QPushButton("全部重新检测", self)
        detect_all.setProperty("role", "ghost")
        detect_all.setCursor(QCursor(Qt.PointingHandCursor))
        detect_all.clicked.connect(self.detect_all)
        head.addWidget(detect_all)
        root.addLayout(head)

        hint = QLabel(
            "启用后的来源会参与并行搜索与更新检查；安装动作始终通过该来源的原生命令执行。",
            self,
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 4, 8, 20)
        body.setSpacing(12)
        for source in self.ctx.all_sources():
            card = SourceCard(self.ctx, source, self._on_toggle, inner)
            body.addWidget(card)
            self.cards[source.key] = card
        body.addStretch(1)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

    def _on_toggle(self, key: str, enabled: bool) -> None:
        self.ctx.settings.set_source_enabled(key, enabled)
        label = self.ctx.sources[key].label if key in self.ctx.sources else key
        toast(self.window(), f"{label} 已{'启用' if enabled else '停用'}", "ok")
        self._update_summary()

    def _update_summary(self) -> None:
        enabled = len(self.ctx.enabled_sources())
        total = len(self.ctx.sources)
        self.summary.setText(f"已启用 {enabled} / {total} 个来源")

    def detect_all(self) -> None:
        for card in self.cards.values():
            card.detect()
        self._update_summary()

    def refresh(self) -> None:
        self._update_summary()
        for card in self.cards.values():
            if card.state_pill.text() == "检测中":
                continue
            card.detect()