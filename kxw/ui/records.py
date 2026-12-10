"""安装记录页（SQLite 持久化）。"""

from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..theme import ERR, MUTED, OK, WARN
from .context import AppContext
from .widgets import SOURCE_LABELS, toast

_STATUS_MAP = {
    "success": ("成功", OK),
    "failed": ("失败", ERR),
    "cancelled": ("已取消", WARN),
}


class RecordsPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 22, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("安装记录", self)
        title.setObjectName("PageTitle")
        head.addWidget(title)
        self.stats = QLabel("", self)
        self.stats.setObjectName("Muted")
        head.addWidget(self.stats, 0, Qt.AlignBottom)
        head.addStretch(1)
        refresh = QPushButton("刷新", self)
        refresh.setProperty("role", "ghost")
        refresh.setCursor(QCursor(Qt.PointingHandCursor))
        refresh.clicked.connect(self.refresh)
        head.addWidget(refresh)
        clear = QPushButton("清空记录", self)
        clear.setProperty("role", "danger")
        clear.setCursor(QCursor(Qt.PointingHandCursor))
        clear.clicked.connect(self._clear)
        head.addWidget(clear)
        root.addLayout(head)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            ["时间", "软件", "包 ID", "来源", "版本", "操作", "结果"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        root.addWidget(self.table, 1)

        self.empty = QLabel("暂无记录 · 安装或升级完成后会自动写入", self)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet(f"color: {MUTED}; font-size: 13px;")
        root.addWidget(self.empty)

    # ---------- 数据 ----------
    def refresh(self) -> None:
        rows = self.ctx.db.records(300)
        stats = self.ctx.db.stats()
        self.stats.setText(
            f"共 {stats['total']} 条 · 成功 {stats['success']} · 失败 {stats['failed']}"
        )
        self.table.setRowCount(0)
        for row in rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            ts = time.strftime("%m-%d %H:%M:%S", time.localtime(row["ts"]))
            values = [
                ts,
                row["name"] or "",
                row["pkg_id"] or "",
                SOURCE_LABELS.get(row["source"] or "", row["source"] or ""),
                row["version"] or "",
                row["action"] or "",
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(index, col, item)
            label, color = _STATUS_MAP.get(row["status"], (row["status"], MUTED))
            item = QTableWidgetItem(label)
            item.setToolTip(row["message"] or "")
            item.setForeground(QColor(color))
            self.table.setItem(index, 6, item)
            self.table.setRowHeight(index, 38)
        self.empty.setVisible(not rows)
        self.table.setVisible(bool(rows))

    def _clear(self) -> None:
        if not self.ctx.db.records(1):
            toast(self.window(), "没有可清空的记录", "warn")
            return
        confirm = QMessageBox.question(
            self,
            "清空记录",
            "确定删除全部安装记录吗？此操作不可撤销。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        self.ctx.db.clear_records()
        self.refresh()
        toast(self.window(), "记录已清空", "ok")