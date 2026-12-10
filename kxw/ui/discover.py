"""全部软件 / 搜索结果页。"""

from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Qt, Signal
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

from ..catalog import CatalogService, cache_age, load_cache
from ..config import CATEGORIES
from ..models import Package
from ..search import SearchPayload, SearchService, SourceReport, featured_packages
from ..theme import ACCENT, MUTED
from .context import AppContext
from .widgets import (
    SOURCE_LABELS,
    CardGrid,
    Chip,
    DiagnosticsPanel,
    EmptyState,
    toast,
)

_CATEGORY_ORDER = CATEGORIES


class DiscoverPage(QWidget):
    package_selected = Signal(object)

    PAGE_SIZE = 30  # 每次追加的卡片数
    INITIAL_PAGES = 2  # 首屏渲染的批次数
    MAX_CARDS = 600  # 单次浏览最多渲染的卡片数（避免上万控件拖慢界面）

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.service = SearchService(self)
        self.service.source_result.connect(self._on_source_result)
        self.service.finished.connect(self._on_finished)

        self.catalog = CatalogService(self)
        self.catalog.batch.connect(self._on_catalog_batch)
        self.catalog.progress.connect(self._on_catalog_progress)
        self.catalog.finished.connect(self._on_catalog_finished)
        self.catalog.failed.connect(self._on_catalog_failed)

        self.all_packages: list[Package] = []  # 当前列表（搜索结果为搜索结果）
        self._library: list[Package] = []  # 全量软件目录
        self._library_keys: set[str] = set()
        self._visible: list[Package] = []
        self._cursor = 0
        self._filter = ""
        self.reports: list[SourceReport] = []
        self.query = ""
        self.mode = "library"  # library / search
        self.category = "全部"
        self.source_filter = ""
        self.only_source = ""
        self._seen: set[str] = set()
        self._searching = False
        self._elapsed = 0.0
        self._pending: list[Package] = []
        self._render_ver = 0
        self._limit = 80
        self._search_guard = 0.0
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self._apply_filter)

        self._build()
        self.ctx.icons.icon_ready.connect(self.grid_on_icon)
        self._load_library()

    # ---------- 构建 ----------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 22, 10)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(10)
        self.title = QLabel("全部软件", self)
        self.title.setObjectName("PageTitle")
        head.addWidget(self.title)
        self.count_label = QLabel("", self)
        self.count_label.setObjectName("Muted")
        head.addWidget(self.count_label, 0, Qt.AlignBottom)
        head.addStretch(1)
        self.refresh_btn = QPushButton("刷新目录", self)
        self.refresh_btn.setProperty("role", "ghost")
        self.refresh_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.refresh_btn.clicked.connect(self.reload_library)
        head.addWidget(self.refresh_btn)
        self.diag_btn = QPushButton("搜索诊断", self)
        self.diag_btn.setProperty("role", "ghost")
        self.diag_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.diag_btn.clicked.connect(self._toggle_diagnostics)
        self.diag_btn.hide()
        head.addWidget(self.diag_btn)
        root.addLayout(head)

        chips_scroll = QScrollArea(self)
        chips_scroll.setWidgetResizable(True)
        chips_scroll.setFixedHeight(40)
        chips_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        chips_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        chip_host = QWidget()
        chip_row = QHBoxLayout(chip_host)
        chip_row.setContentsMargins(0, 0, 0, 0)
        chip_row.setSpacing(8)
        self.category_chips: dict[str, Chip] = {}
        for name in _CATEGORY_ORDER:
            chip = Chip(name, name == "全部", chip_host)
            chip.clicked.connect(lambda _=False, n=name: self._set_category(n))
            chip_row.addWidget(chip)
            self.category_chips[name] = chip
        chip_row.addStretch(1)
        chips_scroll.setWidget(chip_host)
        root.addWidget(chips_scroll)

        self.source_row_widget = QWidget(self)
        source_row = QHBoxLayout(self.source_row_widget)
        source_row.setContentsMargins(0, 0, 0, 0)
        source_row.setSpacing(8)
        self.source_chips: dict[str, Chip] = {}
        all_chip = Chip("全部来源", True, self.source_row_widget)
        all_chip.clicked.connect(lambda: self._set_source_filter(""))
        source_row.addWidget(all_chip)
        self.source_chips[""] = all_chip
        for key in ("winget", "msstore", "choco", "scoop"):
            chip = Chip(SOURCE_LABELS[key], False, self.source_row_widget)
            chip.clicked.connect(lambda _=False, k=key: self._set_source_filter(k))
            source_row.addWidget(chip)
            self.source_chips[key] = chip
        source_row.addStretch(1)
        self.source_row_widget.hide()
        root.addWidget(self.source_row_widget)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 4, 6, 20)
        inner_layout.setSpacing(12)

        self.grid = CardGrid(self.ctx.icons, inner)
        self.grid.card_clicked.connect(self.package_selected.emit)
        inner_layout.addWidget(self.grid)

        self.empty = EmptyState(
            "⌕",
            "没有找到匹配的软件",
            "试试更换关键词，或直接输入包 ID（如 Microsoft.VisualStudioCode）",
            "重新检索",
            inner,
        )
        self.empty.button.clicked.connect(self._retry)
        self.empty.hide()
        inner_layout.addWidget(self.empty)

        self.more_btn = QPushButton("加载更多", inner)
        self.more_btn.setProperty("role", "ghost")
        self.more_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.more_btn.clicked.connect(self._append_page)
        self.more_btn.hide()
        more_row = QHBoxLayout()
        more_row.addStretch(1)
        more_row.addWidget(self.more_btn)
        more_row.addStretch(1)
        inner_layout.addLayout(more_row)

        self.diag = DiagnosticsPanel(inner)
        self.diag.hide()
        inner_layout.addWidget(self.diag)
        inner_layout.addStretch(1)

        self.scroll.setWidget(inner)
        root.addWidget(self.scroll, 1)

        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    # ---------- 全量目录 ----------
    def _load_library(self) -> None:
        # 内置目录先兜底，保证无网络/首次启动也有内容
        self._library = list(featured_packages())
        self._library_keys = {p.key for p in self._library}
        cached = load_cache()
        if cached:
            extra = [p for p in cached if p.key not in self._library_keys]
            for pkg in extra:
                self._library_keys.add(pkg.key)
            self._library.extend(extra)
        self.show_library()
        if not cached or cache_age() > 6 * 3600:
            self.catalog.start()

    def reload_library(self) -> None:
        if self.catalog.running:
            toast(self.window(), "目录正在加载中…", "info")
            return
        self._library = []
        self._library_keys.clear()
        self.category = "全部"
        for key, chip in self.category_chips.items():
            chip.setChecked(key == "全部")
        self.count_label.setText("正在重新抓取全量目录…")
        self.catalog.start()
        toast(self.window(), "已开始刷新全量软件目录", "info")

    def _on_catalog_batch(self, fresh: list[Package]) -> None:
        added: list[Package] = []
        for pkg in fresh:
            if pkg.key in self._library_keys:
                continue
            self._library_keys.add(pkg.key)
            added.append(pkg)
        if not added:
            return
        self._library.extend(added)
        # 目录还在抓取时，把新包直接追加到当前列表末尾（不打断浏览）
        if self.mode == "library" and not self._filter and self.category == "全部":
            self.all_packages = self._library
            if self._cursor < self.MAX_CARDS:
                self._visible = self._filtered()
                self._cursor = min(len(self._visible), self._cursor + len(added))
                self.grid.append(added)
            self._update_count()

    def _on_catalog_progress(self, done: int, total: int) -> None:
        if self.mode == "library":
            self.count_label.setText(
                f"已收录 {len(self._library):,} 款 · 正在加载目录 {done}/{total}"
            )

    def _on_catalog_finished(self, total: int) -> None:
        self._library.sort(key=lambda p: (p.name.lower(), p.id.lower()))
        self._library_keys = {p.key for p in self._library}
        if self.mode == "library":
            self._render(keep_scroll=True)
        toast(self.window(), f"软件目录已更新，共 {len(self._library):,} 款", "ok")

    def _on_catalog_failed(self, message: str) -> None:
        if not self._library:
            self._show_empty("无法加载软件目录", f"{message}。可到「软件源」页检查 WinGet 状态")
        else:
            toast(self.window(), f"目录刷新失败：{message}", "warn")

    # ---------- 模式 ----------
    def show_library(self) -> None:
        self.mode = "library"
        self.query = ""
        self._filter = ""
        self._debounce.stop()
        self.title.setText("全部软件")
        self.source_row_widget.hide()
        self.diag.hide()
        self.diag_btn.hide()
        self.refresh_btn.show()
        self.empty.hide()
        self.all_packages = self._library
        self._render()
        if not self._library and not self.catalog.running:
            self._show_empty("暂无软件目录", "点击右上角「刷新目录」抓取全量软件列表")

    def set_filter(self, text: str) -> None:
        """库模式下的即时本地过滤（防抖，不发起网络检索）。"""
        self._filter = (text or "").strip()
        # 搜索刚触发时输入框内容与查询一致，此时残留的 textChanged 不应打断搜索
        if (
            self.mode == "search"
            and self._filter == self.query
            and time.monotonic() < self._search_guard
        ):
            return
        if self.mode != "library":
            # 从搜索结果切回目录浏览
            self.mode = "library"
            self.query = ""
            self.source_row_widget.hide()
            self.diag.hide()
            self.diag_btn.hide()
            self.refresh_btn.show()
            self.all_packages = self._library
        self._debounce.start()

    def _apply_filter(self) -> None:
        if self.mode != "library":
            return
        self.title.setText(f"“{self._filter}” 匹配结果" if self._filter else "全部软件")
        self._render()
        if self._filter and not self._visible:
            self._show_empty(
                "本地目录没有匹配项",
                "按回车可到各软件源联网检索更多结果",
            )

    def start_search(self, query: str, only_source: str = "") -> None:
        query = (query or "").strip()
        if not query:
            self.show_library()
            return
        self.mode = "search"
        self.query = query
        self.only_source = only_source
        self._debounce.stop()
        self._search_guard = time.monotonic() + 1.5
        self.title.setText(f"“{query}” 的搜索结果")
        self.all_packages = []
        self.reports = []
        self._seen.clear()
        self._searching = True
        self._elapsed = 0.0
        self._pending = []
        self._visible = []
        self._cursor = 0
        self._render_ver += 1
        self.grid.clear()
        self.empty.hide()
        self.diag.hide()
        self.diag_btn.hide()
        self.refresh_btn.hide()
        self.more_btn.hide()
        self.source_row_widget.show()
        self.count_label.setText("正在并行检索各软件源…")

        sources = self.ctx.enabled_sources()
        if only_source:
            sources = [s for s in sources if s.key == only_source]
            if not sources:
                source = self.ctx.sources.get(only_source)
                sources = [source] if source else []
        if not sources:
            self._searching = False
            self.count_label.setText("未启用任何软件源")
            self._show_empty("没有启用的软件源", "请到「软件源」页开启至少一个来源")
            return
        self.service.search(query, sources, limit=self._limit)

    def _show_empty(self, title: str, subtitle: str) -> None:
        self.empty.hide()
        labels = self.empty.findChildren(QLabel)
        if len(labels) >= 3:
            labels[1].setText(title)
            labels[2].setText(subtitle)
        self.empty.show()

    # ---------- 搜索回调 ----------
    def _on_source_result(self, payload: SearchPayload) -> None:
        self.reports.append(payload.report)
        if not payload.report.ok:
            return
        fresh = [p for p in payload.packages if p.key not in self._seen]
        for pkg in fresh:
            self._seen.add(pkg.key)
        self.all_packages.extend(fresh)
        visible = [p for p in fresh if self._match(p)]
        if visible:
            self._pending = []
            self._render_ver += 1
            self.grid.append(visible)
        self.count_label.setText(f"已返回 {len(self.all_packages)} 项 · 检索中…")

    def _on_finished(self, query: str, total: int, seconds: float, reports) -> None:
        if query != self.query:
            return
        self._searching = False
        self.reports = list(reports or self.reports)
        self._elapsed = seconds
        self.all_packages.sort(key=self._rank)
        self._render()
        if self.mode == "search":
            self.count_label.setText(
                f"共 {len(self._visible)} 项 · 用时 {self._elapsed:.2f}s"
            )
        self.diag_btn.show()
        if total == 0:
            self._show_empty(
                "没有找到匹配的软件",
                "可尝试：缩短关键词、切换来源，或在「软件源」页检查各来源状态",
            )
        else:
            self.empty.hide()

    def _rank(self, pkg: Package):
        q = self.query.lower().strip()
        name, pid = pkg.name.lower(), pkg.id.lower()
        if q:
            hit = 0 if (q in name or q in pid) else 1
            prefix = 0 if name.startswith(q) else 1
        else:
            hit = prefix = 0
        return (hit, prefix, 0 if pkg.source == "winget" else 1,
                0 if pkg.version else 1, name)

    # ---------- 过滤与分页 ----------
    def _match(self, pkg: Package) -> bool:
        if self.category != "全部" and pkg.category != self.category:
            return False
        if self.source_filter and pkg.source != self.source_filter:
            return False
        if self.mode == "library" and self._filter:
            q = self._filter.lower()
            if q not in pkg.name.lower() and q not in pkg.id.lower():
                return False
        return True

    def _filtered(self) -> list[Package]:
        return [p for p in self.all_packages if self._match(p)]

    def _set_category(self, name: str) -> None:
        self.category = name
        for key, chip in self.category_chips.items():
            chip.setChecked(key == name)
        self._render()

    def _set_source_filter(self, key: str) -> None:
        self.source_filter = key
        for chip_key, chip in self.source_chips.items():
            chip.setChecked(chip_key == key)
        self._render()

    def _render(self, keep_scroll: bool = False) -> None:
        bar = self.scroll.verticalScrollBar()
        saved = bar.value()
        self._visible = self._filtered()
        self._cursor = 0
        self._render_ver += 1
        self.grid.clear()
        self._pending = []
        for _ in range(self.INITIAL_PAGES):
            self._append_page(count=False)
        if keep_scroll:
            bar.setValue(min(saved, bar.maximum()))
        else:
            bar.setValue(0)
        if self._visible:
            self.empty.hide()
        self._update_count()

    def _append_page(self, count: bool = True) -> None:
        if self._searching:
            return
        end = min(self._cursor + self.PAGE_SIZE, len(self._visible), self.MAX_CARDS)
        batch = self._visible[self._cursor:end]
        if not batch:
            self.more_btn.hide()
            return
        self._cursor = end
        self.grid.append(batch)
        if count:
            self._update_count()

    def _on_scrolled(self, value: int) -> None:
        if self.mode != "library" or self._searching:
            return
        bar = self.scroll.verticalScrollBar()
        if bar.maximum() - value < 500:
            self._append_page()

    def _update_count(self) -> None:
        if self.mode != "library":
            return
        total = len(self._visible)
        shown = min(self._cursor, total)
        if not total:
            self.count_label.setText("")
            self.more_btn.hide()
            return
        if total > self.MAX_CARDS and shown >= self.MAX_CARDS:
            self.count_label.setText(
                f"已显示 {shown:,} / {total:,} 款 · 用分类或关键词缩小范围"
            )
            self.more_btn.hide()
        else:
            self.count_label.setText(f"共 {total:,} 款 · 已显示 {shown:,}")
            self.more_btn.setVisible(shown < total)

    def _retry(self) -> None:
        if self.query:
            self.start_search(self.query)
        else:
            self.show_library()

    def _toggle_diagnostics(self) -> None:
        if self.diag.isVisible():
            self.diag.hide()
            return
        self.diag.set_reports(self.reports, len(self.all_packages))
        self.diag.show()

    def grid_on_icon(self, key: str) -> None:
        for card in self.grid._cards:  # noqa: SLF001 - 同模块协作
            card.refresh_icon(key)
