"""软件更新页：聚合各来源的可升级列表。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..async_utils import run_async
from ..models import Package
from ..theme import ACCENT, MUTED, OK
from .context import AppContext
from .widgets import SOURCE_LABELS, Pill, SourcePill, toast


class UpdateRow(QFrame):
    def __init__(self, row: dict, on_upgrade, parent=None):
        super().__init__(parent)
        self.row = row
        self.setProperty("card", "flat")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        info = QVBoxLayout()
        info.setSpacing(3)
        name = QLabel(row.get("name") or row.get("id", ""), self)
        name.setObjectName("CardName")
        info.addWidget(name)
        ident = QLabel(row.get("id", ""), self)
        ident.setObjectName("CardId")
        info.addWidget(ident)
        layout.addLayout(info, 1)

        layout.addWidget(SourcePill(row.get("source", ""), self))

        current = QLabel(row.get("current", "—"), self)
        current.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        layout.addWidget(current)
        arrow = QLabel("→", self)
        arrow.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(arrow)
        latest = QLabel(row.get("available", "—"), self)
        latest.setStyleSheet(f"color: {OK}; font-size: 12px; font-weight: 600;")
        layout.addWidget(latest)

        button = QPushButton("升级", self)
        button.setProperty("role", "ghost")
        button.setCursor(QCursor(Qt.PointingHandCursor))
        button.clicked.connect(lambda: on_upgrade(self.row))
        layout.addWidget(button)


class UpdatesPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._rows: list[dict] = []
        self._loading = False
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 22, 12)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("软件更新", self)
        title.setObjectName("PageTitle")
        head.addWidget(title)
        self.status = QLabel("点击「检查更新」扫描已安装软件的可用版本", self)
        self.status.setObjectName("Muted")
        head.addWidget(self.status, 0, Qt.AlignBottom)
        head.addStretch(1)
        self.all_btn = QPushButton("全部升级", self)
        self.all_btn.setProperty("role", "ghost")
        self.all_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.all_btn.clicked.connect(self.upgrade_all)
        self.all_btn.setEnabled(False)
        head.addWidget(self.all_btn)
        self.check_btn = QPushButton("检查更新", self)
        self.check_btn.setProperty("role", "primary")
        self.check_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.check_btn.clicked.connect(self.refresh)
        head.addWidget(self.check_btn)
        root.addLayout(head)

        hint = QLabel(
            "升级通过各软件源原生命令执行（winget upgrade / choco upgrade / scoop update），"
            "结果会写入「安装记录」。",
            self,
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 6, 8, 20)
        self.body.setSpacing(10)
        self.body.addStretch(1)
        self.scroll.setWidget(inner)
        root.addWidget(self.scroll, 1)
        self._inner = inner
        self._hint_row = QLabel(
            "尚未检查更新 · 点击右上角「检查更新」扫描已安装软件", inner
        )
        self._hint_row.setAlignment(Qt.AlignCenter)
        self._hint_row.setStyleSheet(f"color: {MUTED}; font-size: 13px; padding: 50px;")
        self.body.insertWidget(0, self._hint_row)

    # ---------- 检查 ----------
    def refresh(self) -> None:
        if self._loading:
            return
        sources = self.ctx.enabled_sources()
        if not sources:
            self.status.setText("没有启用的软件源")
            return
        self._loading = True
        self.check_btn.setEnabled(False)
        self.check_btn.setText("检查中…")
        self.status.setText("正在检查各软件源的可用更新…")
        self._clear()

        def collect() -> list[dict]:
            rows: list[dict] = []
            for source in sources:
                try:
                    rows.extend(source.outdated())
                except Exception:
                    continue
            return rows

        run_async(collect, self._done, self._failed)

    def _done(self, rows: list[dict]) -> None:
        self._loading = False
        self.check_btn.setEnabled(True)
        self.check_btn.setText("检查更新")
        self._rows = rows or []
        self._clear()
        if not self._rows:
            self.status.setText("所有软件都是最新版本")
            self.all_btn.setEnabled(False)
            empty = QLabel("暂无可用更新 · 已是最新状态", self._inner)
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color: {MUTED}; font-size: 13px; padding: 40px;")
            self.body.insertWidget(0, empty)
            return
        self.status.setText(f"发现 {len(self._rows)} 个可升级项")
        self.all_btn.setEnabled(True)
        for row in self._rows:
            widget = UpdateRow(row, self.upgrade_row, self._inner)
            self.body.insertWidget(self.body.count() - 1, widget)

    def _failed(self, message: str) -> None:
        self._loading = False
        self.check_btn.setEnabled(True)
        self.check_btn.setText("检查更新")
        self.status.setText(f"检查失败：{message}")
        toast(self.window(), f"检查更新失败：{message}", "error")

    def _clear(self) -> None:
        while self.body.count() > 1:
            item = self.body.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()

    # ---------- 升级 ----------
    def upgrade_row(self, row: dict) -> None:
        pkg = Package(
            id=row.get("id", ""),
            name=row.get("name") or row.get("id", ""),
            source=row.get("source", ""),
            version=row.get("available", ""),
        )
        try:
            self.ctx.tasks.submit(pkg, "upgrade", version=row.get("available", ""))
        except Exception as exc:
            toast(self.window(), f"升级失败：{exc}", "error")
            return
        toast(self.window(), f"已开始升级：{pkg.name}", "ok")

    def upgrade_all(self) -> None:
        if not self._rows:
            return
        count = 0
        for row in self._rows:
            pkg = Package(
                id=row.get("id", ""),
                name=row.get("name") or row.get("id", ""),
                source=row.get("source", ""),
                version=row.get("available", ""),
            )
            try:
                self.ctx.tasks.submit(pkg, "upgrade", version=row.get("available", ""))
                count += 1
            except Exception:
                continue
        if count:
            toast(self.window(), f"已提交 {count} 个升级任务", "ok")