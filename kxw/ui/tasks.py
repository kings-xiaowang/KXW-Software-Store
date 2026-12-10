"""任务中心：队列、实时进度、速度、取消与重试。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QColor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import (
    ACTION_LABELS,
    CANCELLED,
    FAILED,
    QUEUED,
    RUNNING,
    STATUS_LABELS,
    SUCCESS,
    Task,
)
from ..theme import ACCENT, ERR, MUTED, OK, TEXT_DIM, WARN
from ..utils import human_bytes, short_text
from .context import AppContext
from .widgets import SOURCE_LABELS, Pill, SourcePill, toast

_STATUS_COLORS = {
    QUEUED: MUTED,
    RUNNING: ACCENT,
    SUCCESS: OK,
    FAILED: ERR,
    CANCELLED: WARN,
}


class TaskRow(QFrame):
    def __init__(self, manager, task: Task, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.tid = task.tid
        self.setProperty("card", "flat")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.name_label = QLabel(task.name, self)
        self.name_label.setObjectName("CardName")
        top.addWidget(self.name_label)
        top.addWidget(SourcePill(task.source, self))
        self.action_pill = Pill(ACTION_LABELS.get(task.action, task.action), "#5A7CA8", self)
        top.addWidget(self.action_pill)
        top.addStretch(1)
        self.status_label = QLabel("", self)
        self.status_label.setStyleSheet(f"color: {ACCENT}; font-size: 12px; font-weight: 600;")
        top.addWidget(self.status_label)
        self.cancel_btn = self._button("取消", self._cancel, "danger")
        self.retry_btn = self._button("重试", self._retry, "ghost")
        self.remove_btn = self._button("移除", self._remove, "ghost")
        self.log_btn = self._button("日志", self._show_log, "ghost")
        layout.addLayout(top)

        mid = QHBoxLayout()
        mid.setSpacing(12)
        self.bar = QProgressBar(self)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        mid.addWidget(self.bar, 1)
        self.percent_label = QLabel("0%", self)
        self.percent_label.setFixedWidth(52)
        self.percent_label.setAlignment(Qt.AlignRight)
        self.percent_label.setStyleSheet("color: #D8E6F8; font-size: 12px;")
        mid.addWidget(self.percent_label)
        self.speed_label = QLabel("", self)
        self.speed_label.setFixedWidth(96)
        self.speed_label.setAlignment(Qt.AlignRight)
        self.speed_label.setStyleSheet(f"color: {ACCENT}; font-size: 12px;")
        mid.addWidget(self.speed_label)
        layout.addLayout(mid)

        self.message_label = QLabel("", self)
        self.message_label.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)

        self.update_task(task)

    def _button(self, text: str, slot, role: str) -> QPushButton:
        button = QPushButton(text, self)
        button.setProperty("role", role)
        button.setCursor(QCursor(Qt.PointingHandCursor))
        button.clicked.connect(slot)
        button.setFixedHeight(28)
        return button

    def update_task(self, task: Task) -> None:
        self.name_label.setText(task.name)
        color = _STATUS_COLORS.get(task.status, ACCENT)
        status = STATUS_LABELS.get(task.status, task.status)
        if task.status == RUNNING and task.percent >= 0:
            status = f"{status} {task.percent}%"
        self.status_label.setText(status)
        self.status_label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")

        if task.status == RUNNING:
            if task.percent < 0:
                self.bar.setRange(0, 0)
                self.percent_label.setText("…")
            else:
                self.bar.setRange(0, 100)
                self.bar.setValue(task.percent)
                self.percent_label.setText(f"{task.percent}%")
        elif task.status == QUEUED:
            self.bar.setRange(0, 0)
            self.percent_label.setText("等待")
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(100 if task.status == SUCCESS else task.percent if task.percent > 0 else 100)
            self.percent_label.setText("完成" if task.status == SUCCESS else "—")

        self.speed_label.setText(human_bytes(task.speed) + "/s" if task.speed else "")
        message = task.message or ""
        if task.status in (SUCCESS, FAILED, CANCELLED) and task.duration:
            message = f"{message} · 用时 {task.duration:.1f}s"
        self.message_label.setText(short_text(message, 130))

        running = task.status == RUNNING
        queued = task.status == QUEUED
        self.cancel_btn.setVisible(running or queued)
        self.retry_btn.setVisible(task.status in (FAILED, CANCELLED))
        self.remove_btn.setVisible(task.status in (SUCCESS, FAILED, CANCELLED))
        self.log_btn.setVisible(bool(task.log))

    # ---------- 操作 ----------
    def _cancel(self) -> None:
        self.manager.cancel(self.tid)

    def _retry(self) -> None:
        self.manager.retry(self.tid)

    def _remove(self) -> None:
        self.manager.remove(self.tid)
        self.setParent(None)
        self.deleteLater()

    def _show_log(self) -> None:
        task = self.manager.task(self.tid)
        if not task:
            return
        dialog = QDialog(self.window())
        dialog.setWindowTitle(f"任务日志 · {task.name}")
        dialog.resize(760, 480)
        layout = QVBoxLayout(dialog)
        view = QPlainTextEdit(dialog)
        view.setObjectName("LogView")
        view.setReadOnly(True)
        view.setPlainText(task.log or "暂无日志")
        layout.addWidget(view)
        dialog.exec()


class TasksPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._rows: dict[str, TaskRow] = {}
        self._build()
        ctx.tasks.task_changed.connect(self._on_changed)
        ctx.tasks.task_finished.connect(lambda *_: self._update_summary())

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 22, 12)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("任务中心", self)
        title.setObjectName("PageTitle")
        head.addWidget(title)
        self.summary = QLabel("", self)
        self.summary.setObjectName("Muted")
        head.addWidget(self.summary, 0, Qt.AlignBottom)
        head.addStretch(1)
        clear_btn = QPushButton("清除已完成", self)
        clear_btn.setProperty("role", "ghost")
        clear_btn.setCursor(QCursor(Qt.PointingHandCursor))
        clear_btn.clicked.connect(self._clear_finished)
        head.addWidget(clear_btn)
        root.addLayout(head)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 4, 8, 20)
        self.body.setSpacing(10)
        self.body.addStretch(1)
        self.scroll.setWidget(inner)
        root.addWidget(self.scroll, 1)
        self._inner = inner
        self._empty = QLabel("暂无任务 · 在软件详情页点击「安装」开始", inner)
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setStyleSheet(f"color: {MUTED}; font-size: 13px; padding: 50px;")
        self._empty.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.body.insertWidget(0, self._empty)

    # ---------- 刷新 ----------
    def refresh(self) -> None:
        tasks = self.ctx.tasks.tasks()
        seen = set()
        for index, task in enumerate(tasks):
            seen.add(task.tid)
            row = self._rows.get(task.tid)
            if row is None:
                row = TaskRow(self.ctx.tasks, task, self._inner)
                self._rows[task.tid] = row
                self.body.insertWidget(index, row)
            else:
                row.update_task(task)
        for tid in list(self._rows):
            if tid not in seen:
                row = self._rows.pop(tid)
                row.setParent(None)
                row.deleteLater()
        self._empty.setVisible(not tasks)
        self._update_summary()

    def _on_changed(self, tid: str) -> None:
        task = self.ctx.tasks.task(tid)
        if not task:
            self.refresh()
            return
        row = self._rows.get(tid)
        if row is None:
            self.refresh()
            return
        row.update_task(task)
        self._empty.setVisible(False)
        self._update_summary()

    def _update_summary(self) -> None:
        tasks = self.ctx.tasks.tasks()
        running = sum(1 for t in tasks if t.status == RUNNING)
        queued = sum(1 for t in tasks if t.status == QUEUED)
        done = sum(1 for t in tasks if t.status == SUCCESS)
        failed = sum(1 for t in tasks if t.status == FAILED)
        self.summary.setText(
            f"进行中 {running} · 排队 {queued} · 完成 {done} · 失败 {failed}"
        )

    def _clear_finished(self) -> None:
        self.ctx.tasks.clear_finished()
        self.refresh()
        toast(self.window(), "已清理完成的任务", "ok")