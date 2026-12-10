"""主窗口：侧边导航 + 顶部搜索 + 页面容器。"""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPixmap,
    QShortcut,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __name__ as _pkg  # noqa: F401
from ..async_utils import run_async
from ..config import APP_NAME, APP_SHORT, APP_VERSION, DATA_DIR
from ..models import Package, SUCCESS, FAILED
from ..search import SearchService
from ..theme import ACCENT, ERR, MUTED, OK, WARN
from ..utils import store_id_from_text
from .context import AppContext
from .detail import DetailPage
from .discover import DiscoverPage
from .records import RecordsPage
from .sources import SourcesPage
from .tasks import TasksPage
from .updates import UpdatesPage
from .widgets import Pill, toast

PAGE_DISCOVER = 0
PAGE_DETAIL = 1
PAGE_UPDATES = 2
PAGE_TASKS = 3
PAGE_RECORDS = 4
PAGE_SOURCES = 5

NAV_ITEMS = [
    ("▤", "全部软件", PAGE_DISCOVER),
    ("↑", "更新", PAGE_UPDATES),
    ("☰", "任务", PAGE_TASKS),
    ("◷", "记录", PAGE_RECORDS),
    ("⚙", "软件源", PAGE_SOURCES),
]

_PREFIX_RE = re.compile(r"^(winget|msstore|store|choco|scoop)\s*[:：]\s*(.+)$", re.I)


def app_icon() -> QIcon:
    pix = QPixmap(128, 128)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    grad = QLinearGradient(0, 0, 128, 128)
    grad.setColorAt(0, QColor("#2E7BFF"))
    grad.setColorAt(1, QColor("#46C8FF"))
    painter.setBrush(grad)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(4, 4, 120, 120, 28, 28)
    font = QFont("Segoe UI")
    font.setPixelSize(62)
    font.setWeight(QFont.Black)
    painter.setFont(font)
    painter.setPen(QColor(255, 255, 255, 245))
    painter.drawText(pix.rect(), Qt.AlignCenter, "K")
    painter.end()
    return QIcon(pix)


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} · 多源软件市场")
        self.setWindowIcon(app_icon())
        size = ctx.settings.get("window_size") or [1360, 880]
        self.resize(int(size[0]), int(size[1]))
        self.setMinimumSize(1120, 720)
        self._source_states: dict[str, str] = {}
        self._build()
        self._probe_sources()
        ctx.tasks.task_finished.connect(self._on_task_finished)
        ctx.tasks.task_changed.connect(lambda _tid: self._update_task_chip())
        QTimer.singleShot(200, self._focus_search)

    # ---------- 构建 ----------
    def _build(self) -> None:
        central = QWidget(self)
        central.setObjectName("Root")
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        right = QWidget(central)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self._build_topbar())

        self.stack = QStackedWidget(right)
        self.discover = DiscoverPage(self.ctx, self.stack)
        self.detail = DetailPage(self.ctx, self.stack)
        self.updates = UpdatesPage(self.ctx, self.stack)
        self.tasks = TasksPage(self.ctx, self.stack)
        self.records = RecordsPage(self.ctx, self.stack)
        self.sources = SourcesPage(self.ctx, self.stack)
        for page in (
            self.discover,
            self.detail,
            self.updates,
            self.tasks,
            self.records,
            self.sources,
        ):
            self.stack.addWidget(page)
        right_layout.addWidget(self.stack, 1)
        right_layout.addWidget(self._build_footer())

        layout.addWidget(right, 1)
        self.setCentralWidget(central)

        self.discover.package_selected.connect(self.open_detail)
        self.detail.back_requested.connect(lambda: self.switch_page(PAGE_DISCOVER))

        shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        shortcut.activated.connect(self._focus_search)

    def _build_sidebar(self) -> QWidget:
        side = QWidget(self)
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(16, 22, 16, 18)
        layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel(side)
        logo.setPixmap(app_icon().pixmap(38, 38))
        brand_row.addWidget(logo)
        text_col = QVBoxLayout()
        text_col.setSpacing(0)
        brand = QLabel(APP_SHORT, side)
        brand.setObjectName("Brand")
        text_col.addWidget(brand)
        sub = QLabel("SOFTWARE MARKET", side)
        sub.setObjectName("BrandSub")
        text_col.addWidget(sub)
        brand_row.addLayout(text_col)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        layout.addSpacing(22)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: dict[int, QPushButton] = {}
        for glyph, label, index in NAV_ITEMS:
            button = QPushButton(f"  {glyph}    {label}", side)
            button.setObjectName("NavBtn")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedHeight(42)
            button.clicked.connect(lambda _=False, i=index: self.switch_page(i))
            layout.addWidget(button)
            self._nav_group.addButton(button)
            self._nav_buttons[index] = button
        self._nav_buttons[PAGE_DISCOVER].setChecked(True)
        layout.addStretch(1)

        tip = QLabel("本地运行 · 数据仅保存在本机", side)
        tip.setStyleSheet(f"color: {MUTED}; font-size: 10px;")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        version = QLabel(f"v{APP_VERSION}", side)
        version.setStyleSheet("color: #4E6180; font-size: 10px;")
        layout.addWidget(version)
        return side

    def _build_topbar(self) -> QWidget:
        bar = QWidget(self)
        bar.setObjectName("TopBar")
        bar.setFixedHeight(66)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 0, 24, 0)
        layout.setSpacing(14)

        self.search_box = QFrame(bar)
        self.search_box.setObjectName("SearchBox")
        self.search_box.setFixedHeight(42)
        self.search_box.setMinimumWidth(380)
        self.search_box.setMaximumWidth(680)
        box = QHBoxLayout(self.search_box)
        box.setContentsMargins(14, 0, 8, 0)
        box.setSpacing(8)
        icon = QLabel("⌕", self.search_box)
        icon.setStyleSheet(f"color: {MUTED}; font-size: 17px;")
        box.addWidget(icon)
        self.search_input = QLineEdit(self.search_box)
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText(
            "搜索软件名 / 包 ID / Store 链接（支持 winget:、choco: 前缀）"
        )
        self.search_input.returnPressed.connect(self.do_search)
        self.search_input.textChanged.connect(self._on_search_text)
        self.search_input.installEventFilter(self)
        box.addWidget(self.search_input, 1)
        clear = QPushButton("✕", self.search_box)
        clear.setCursor(Qt.PointingHandCursor)
        clear.setFixedSize(22, 22)
        clear.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        clear.clicked.connect(self.search_input.clear)
        box.addWidget(clear)
        self.search_button = QPushButton("搜索", self.search_box)
        self.search_button.setProperty("role", "primary")
        self.search_button.setFixedHeight(30)
        self.search_button.setCursor(Qt.PointingHandCursor)
        self.search_button.clicked.connect(self.do_search)
        box.addWidget(self.search_button)
        layout.addWidget(self.search_box, 1)

        self.source_chip = Pill("软件源检测中…", MUTED, bar)
        layout.addWidget(self.source_chip)

        self.task_chip = QPushButton("任务 0", bar)
        self.task_chip.setProperty("role", "ghost")
        self.task_chip.setFixedHeight(34)
        self.task_chip.setCursor(Qt.PointingHandCursor)
        self.task_chip.clicked.connect(lambda: self.switch_page(PAGE_TASKS))
        layout.addWidget(self.task_chip)
        return bar

    def _build_footer(self) -> QWidget:
        footer = QWidget(self)
        footer.setFixedHeight(30)
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(28, 0, 24, 0)
        self.status_label = QLabel(f"数据目录：{DATA_DIR}", footer)
        self.status_label.setStyleSheet("color: #4E6180; font-size: 10px;")
        layout.addWidget(self.status_label)
        layout.addStretch(1)
        tip = QLabel("WinGet · Microsoft Store · Chocolatey · Scoop", footer)
        tip.setStyleSheet("color: #4E6180; font-size: 10px;")
        layout.addWidget(tip)
        return footer

    # ---------- 交互 ----------
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.search_input:
            if event.type() == QEvent.FocusIn:
                self._set_search_focus(True)
            elif event.type() == QEvent.FocusOut:
                self._set_search_focus(False)
        return super().eventFilter(obj, event)

    def _set_search_focus(self, focused: bool) -> None:
        self.search_box.setProperty("focused", "true" if focused else "false")
        self.search_box.style().unpolish(self.search_box)
        self.search_box.style().polish(self.search_box)

    def _focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        button = self._nav_buttons.get(index)
        if button:
            button.setChecked(True)
        elif index == PAGE_DETAIL:
            self._nav_buttons[PAGE_DISCOVER].setChecked(True)
        if index == PAGE_TASKS:
            self.tasks.refresh()
        elif index == PAGE_RECORDS:
            self.records.refresh()
        elif index == PAGE_SOURCES:
            self._update_source_chip()
            if not self._source_states:
                self.sources.detect_all()

    def open_detail(self, pkg: Package) -> None:
        self.detail.load(pkg)
        self.stack.setCurrentIndex(PAGE_DETAIL)
        self._nav_buttons[PAGE_DISCOVER].setChecked(True)

    def _on_search_text(self, text: str) -> None:
        """输入即在本机全量目录里筛选，回车才联网检索全部软件源。"""
        if not hasattr(self, "discover") or not hasattr(self, "stack"):
            return
        index = self.stack.currentIndex()
        if index == PAGE_DETAIL:
            return
        if index != PAGE_DISCOVER:
            self.switch_page(PAGE_DISCOVER)
        self.discover.set_filter(text)

    def do_search(self) -> None:
        text = self.search_input.text().strip()
        if not text:
            self.switch_page(PAGE_DISCOVER)
            self.discover.show_library()
            return
        only = ""
        match = _PREFIX_RE.match(text)
        if match:
            only = match.group(1).lower()
            if only == "store":
                only = "msstore"
            text = match.group(2).strip()
        else:
            store_id = store_id_from_text(text)
            if store_id and "microsoft.com" in text.lower():
                text = store_id
                only = "msstore"
        self.switch_page(PAGE_DISCOVER)
        self.discover.start_search(text, only_source=only)
        self.ctx.settings.set("last_query", text)
        self.ctx.settings.save()

    # ---------- 软件源探测 ----------
    def _probe_sources(self) -> None:
        for key, source in self.ctx.sources.items():
            run_async(
                source.refresh_status,
                lambda result, k=key: self._on_source_state(k, result),
            )

    def _on_source_state(self, key: str, result) -> None:
        state, _message = result
        self._source_states[key] = state
        self._update_source_chip()

    def _update_source_chip(self) -> None:
        total = len(self.ctx.sources)
        if not self._source_states:
            return
        ready = sum(
            1
            for key, state in self._source_states.items()
            if state in ("ready", "degraded") and self.ctx.settings.is_source_enabled(key)
        )
        color = OK if ready == total else (WARN if ready else ERR)
        self.source_chip.setText(f"软件源 {ready}/{total} 就绪")
        self.source_chip.set_color(color)

    # ---------- 任务 ----------
    def _on_task_finished(self, tid: str, status: str) -> None:
        task = self.ctx.tasks.task(tid)
        if not task:
            return
        if status == SUCCESS:
            toast(self, f"{task.name} 已完成", "ok")
        elif status == FAILED:
            toast(self, f"{task.name} 失败：{task.message}", "error")
        self._update_task_chip()
        if self.stack.currentIndex() == PAGE_RECORDS:
            self.records.refresh()

    def _update_task_chip(self) -> None:
        tasks = self.ctx.tasks.tasks()
        active = sum(1 for t in tasks if t.status in ("running", "queued"))
        self.task_chip.setText(f"任务 {active}" if active else "任务")

    # ---------- 关闭 ----------
    def closeEvent(self, event) -> None:  # noqa: N802
        self.ctx.settings.set("window_size", [self.width(), self.height()])
        self.ctx.settings.set("last_query", self.search_input.text().strip())
        self.ctx.settings.save()
        super().closeEvent(event)