"""软件详情页：信息、官方链接、一键安装与实时进度。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QCursor, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..async_utils import run_async
from ..icons import letter_pixmap
from ..models import Package, RUNNING, QUEUED, SUCCESS
from ..theme import ACCENT, ERR, MUTED, OK, SOURCE_COLORS, TEXT_DIM, WARN
from ..utils import human_bytes, short_text
from .context import AppContext
from .widgets import SOURCE_LABELS, Pill, SourcePill, toast


def _kv(title: str, value: str = "—", parent=None) -> tuple[QWidget, QLabel]:
    box = QWidget(parent)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    key = QLabel(title, box)
    key.setObjectName("CardId")
    value_label = QLabel(value or "—", box)
    value_label.setStyleSheet("color: #DCE8F8; font-size: 12px;")
    value_label.setWordWrap(True)
    layout.addWidget(key)
    layout.addWidget(value_label)
    return box, value_label


class DetailPage(QWidget):
    back_requested = Signal()

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.pkg: Package | None = None
        self._installed = ""
        self._task_id = ""
        self._request_key = ""
        self._build()
        ctx.tasks.task_changed.connect(self._on_task_changed)
        ctx.icons.icon_ready.connect(self._on_icon_ready)

    # ---------- 构建 ----------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 14, 22, 10)
        root.setSpacing(10)

        top = QHBoxLayout()
        back = QPushButton("‹  返回", self)
        back.setProperty("role", "ghost")
        back.setCursor(QCursor(Qt.PointingHandCursor))
        back.clicked.connect(self.back_requested.emit)
        top.addWidget(back)
        self.crumb = QLabel("", self)
        self.crumb.setObjectName("Muted")
        top.addWidget(self.crumb)
        top.addStretch(1)
        root.addLayout(top)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(0, 4, 8, 20)
        body.setSpacing(14)

        # 头部卡片
        header = QFrame(inner)
        header.setProperty("card", "true")
        head_layout = QHBoxLayout(header)
        head_layout.setContentsMargins(22, 20, 22, 20)
        head_layout.setSpacing(18)
        self.icon_label = QLabel(header)
        self.icon_label.setFixedSize(84, 84)
        head_layout.addWidget(self.icon_label, 0, Qt.AlignTop)

        info = QVBoxLayout()
        info.setSpacing(6)
        self.name_label = QLabel("—", header)
        self.name_label.setObjectName("DetailName")
        self.name_label.setWordWrap(True)
        info.addWidget(self.name_label)
        self.publisher_label = QLabel("", header)
        self.publisher_label.setObjectName("Muted")
        info.addWidget(self.publisher_label)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        self.pill_holder = QWidget(header)
        self.pill_layout = QHBoxLayout(self.pill_holder)
        self.pill_layout.setContentsMargins(0, 0, 0, 0)
        self.pill_layout.setSpacing(8)
        pills.addWidget(self.pill_holder)
        pills.addStretch(1)
        info.addLayout(pills)
        info.addStretch(1)
        head_layout.addLayout(info, 1)

        actions = QVBoxLayout()
        actions.setSpacing(8)
        self.install_btn = QPushButton("安装", header)
        self.install_btn.setProperty("role", "primary")
        self.install_btn.setMinimumWidth(140)
        self.install_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.install_btn.clicked.connect(lambda: self._submit("install"))
        actions.addWidget(self.install_btn)
        self.uninstall_btn = QPushButton("卸载", header)
        self.uninstall_btn.setProperty("role", "ghost")
        self.uninstall_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.uninstall_btn.clicked.connect(lambda: self._submit("uninstall"))
        actions.addWidget(self.uninstall_btn)
        self.home_btn = QPushButton("打开官网", header)
        self.home_btn.setProperty("role", "ghost")
        self.home_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.home_btn.clicked.connect(self._open_homepage)
        actions.addWidget(self.home_btn)
        actions.addStretch(1)
        head_layout.addLayout(actions, 0)
        body.addWidget(header)

        # 信息卡片
        info_card = QFrame(inner)
        info_card.setProperty("card", "true")
        grid = QGridLayout(info_card)
        grid.setContentsMargins(22, 18, 22, 18)
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(16)
        self.kv_id = _kv("软件包 ID", "—", info_card)
        self.kv_version = _kv("最新版本", "—", info_card)
        self.kv_installed = _kv("已安装版本", "未安装", info_card)
        self.kv_category = _kv("分类", "—", info_card)
        self.kv_license = _kv("许可证", "—", info_card)
        self.kv_source = _kv("来源", "—", info_card)
        for index, (box, _) in enumerate(
            [self.kv_id, self.kv_version, self.kv_installed,
             self.kv_category, self.kv_license, self.kv_source]
        ):
            grid.addWidget(box, index // 3, index % 3)
        body.addWidget(info_card)

        # 简介卡片
        desc_card = QFrame(inner)
        desc_card.setProperty("card", "true")
        desc_layout = QVBoxLayout(desc_card)
        desc_layout.setContentsMargins(22, 18, 22, 20)
        desc_layout.setSpacing(10)
        desc_title = QLabel("软件简介", desc_card)
        desc_title.setObjectName("SectionTitle")
        desc_layout.addWidget(desc_title)
        self.desc_label = QLabel("正在获取简介…", desc_card)
        self.desc_label.setObjectName("DetailDesc")
        self.desc_label.setWordWrap(True)
        self.desc_label.setMaximumWidth(940)
        self.desc_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        desc_layout.addWidget(self.desc_label)
        self.tags_label = QLabel("", desc_card)
        self.tags_label.setWordWrap(True)
        self.tags_label.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        desc_layout.addWidget(self.tags_label)
        body.addWidget(desc_card)

        # 进度卡片
        self.progress_card = QFrame(inner)
        self.progress_card.setProperty("card", "true")
        prog_layout = QVBoxLayout(self.progress_card)
        prog_layout.setContentsMargins(22, 18, 22, 18)
        prog_layout.setSpacing(10)
        prog_head = QHBoxLayout()
        self.prog_title = QLabel("安装进度", self.progress_card)
        self.prog_title.setObjectName("SectionTitle")
        prog_head.addWidget(self.prog_title)
        prog_head.addStretch(1)
        self.prog_speed = QLabel("", self.progress_card)
        self.prog_speed.setStyleSheet(f"color: {ACCENT}; font-size: 12px;")
        prog_head.addWidget(self.prog_speed)
        self.prog_percent = QLabel("", self.progress_card)
        self.prog_percent.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 600;")
        prog_head.addWidget(self.prog_percent)
        prog_layout.addLayout(prog_head)
        self.prog_bar = QProgressBar(self.progress_card)
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setTextVisible(False)
        self.prog_bar.setFixedHeight(8)
        prog_layout.addWidget(self.prog_bar)
        self.prog_msg = QLabel("", self.progress_card)
        self.prog_msg.setObjectName("Muted")
        self.prog_msg.setWordWrap(True)
        prog_layout.addWidget(self.prog_msg)

        log_row = QHBoxLayout()
        self.log_toggle = QPushButton("查看日志", self.progress_card)
        self.log_toggle.setProperty("role", "ghost")
        self.log_toggle.setCursor(QCursor(Qt.PointingHandCursor))
        self.log_toggle.clicked.connect(self._toggle_log)
        log_row.addWidget(self.log_toggle)
        self.copy_cmd_btn = QPushButton("复制安装命令", self.progress_card)
        self.copy_cmd_btn.setProperty("role", "ghost")
        self.copy_cmd_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.copy_cmd_btn.clicked.connect(self._copy_command)
        log_row.addWidget(self.copy_cmd_btn)
        log_row.addStretch(1)
        prog_layout.addLayout(log_row)

        self.log_view = QPlainTextEdit(self.progress_card)
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(400)
        self.log_view.setFixedHeight(150)
        self.log_view.hide()
        prog_layout.addWidget(self.log_view)
        self.progress_card.hide()
        body.addWidget(self.progress_card)
        body.addStretch(1)

        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        self.ctx.tasks.task_log.connect(self._on_task_log)

    # ---------- 载入 ----------
    def load(self, pkg: Package) -> None:
        self.pkg = pkg
        self._installed = ""
        self._task_id = ""
        self._request_key = pkg.key
        self.crumb.setText(f"发现  /  {pkg.name}")
        self.name_label.setText(pkg.name)
        self.publisher_label.setText(pkg.publisher or "未知发布者")
        self.desc_label.setText(pkg.description or "正在获取简介…")
        self.tags_label.setText("")
        self._set_icon()
        self._rebuild_pills(pkg)
        self._set_kv(self.kv_id, pkg.id)
        self._set_kv(self.kv_version, pkg.version or "获取中…")
        self._set_kv(self.kv_installed, "检测中…")
        self._set_kv(self.kv_category, pkg.category or "其他")
        self._set_kv(self.kv_license, pkg.license or "—")
        self._set_kv(self.kv_source, SOURCE_LABELS.get(pkg.source, pkg.source))
        self.install_btn.setText("安装")
        self.install_btn.setEnabled(True)
        self.uninstall_btn.setVisible(pkg.source != "msstore")
        self.home_btn.setEnabled(bool(pkg.homepage))
        self.progress_card.hide()
        self.progress_card.setProperty("state", "")
        self.log_view.clear()
        self.log_view.hide()
        self.log_toggle.setText("查看日志")

        for task in self.ctx.tasks.tasks():
            if task.pkg_id == pkg.id and task.source == pkg.source:
                self._bind_task(task.tid)

        source = self.ctx.sources.get(pkg.source)
        if source is None:
            return

        key = pkg.key
        run_async(
            lambda: source.detail(pkg),
            lambda enriched, key=key: self._apply_detail(enriched, key),
            lambda message, key=key: self._apply_detail_error(message, key),
        )
        run_async(
            lambda: source.installed_version(pkg),
            lambda version, key=key: self._apply_installed(version or "", key),
        )

    def _apply_detail(self, pkg: Package, key: str) -> None:
        if key != self._request_key or self.pkg is None:
            return
        self.pkg = pkg
        if pkg.name:
            self.name_label.setText(pkg.name)
        self.publisher_label.setText(pkg.publisher or "未知发布者")
        self.desc_label.setText(pkg.description or "该软件源未提供简介。")
        self._set_kv(self.kv_version, pkg.version or "—")
        self._set_kv(self.kv_license, pkg.license or "—")
        self._set_kv(self.kv_category, pkg.category or "其他")
        self._set_kv(self.kv_source, SOURCE_LABELS.get(pkg.source, pkg.source))
        self.crumb.setText(f"发现  /  {pkg.name}")
        self._rebuild_pills(pkg)
        self._set_icon()
        self.home_btn.setEnabled(bool(pkg.homepage))
        if pkg.tags:
            self.tags_label.setText("标签：" + " · ".join(list(pkg.tags)[:10]))
        if pkg.icon_url:
            self.ctx.icons.request(pkg)
        if self._installed and pkg.version and self._installed != pkg.version:
            self.install_btn.setText(f"更新到 {pkg.version}")
        elif self._installed:
            self.install_btn.setText("重新安装")

    def _apply_detail_error(self, message: str, key: str) -> None:
        if key == self._request_key:
            self.desc_label.setText(f"无法获取详细信息：{message}")

    def _apply_installed(self, version: str, key: str) -> None:
        if key != self._request_key:
            return
        self._installed = version
        self._set_kv(self.kv_installed, version or "未安装")
        if version:
            self.kv_installed[1].setStyleSheet(f"color: {OK}; font-size: 12px;")
            latest = self.pkg.version if self.pkg else ""
            self.install_btn.setText(
                f"更新到 {latest}" if latest and latest != version else "重新安装"
            )
        else:
            self.kv_installed[1].setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")

    def _set_kv(self, pair, text: str) -> None:
        label = pair[1]
        full = str(text or "—")
        label.setText(short_text(full, 42))
        label.setToolTip(full)

    def _rebuild_pills(self, pkg: Package) -> None:
        while self.pill_layout.count():
            item = self.pill_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.pill_layout.addWidget(SourcePill(pkg.source, self.pill_holder))
        self.pill_layout.addWidget(Pill(pkg.category or "其他", "#5A7CA8", self.pill_holder))
        if pkg.version:
            self.pill_layout.addWidget(Pill("v" + pkg.version, "#3FA9F5", self.pill_holder))

    def _set_icon(self) -> None:
        if not self.pkg:
            return
        pix = self.ctx.icons.cached(self.pkg)
        if pix is None or pix.isNull():
            pix = letter_pixmap(self.pkg, 168)
        self.icon_label.setPixmap(
            pix.scaled(84, 84, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        )

    def _on_icon_ready(self, key: str) -> None:
        if self.pkg and key == self.pkg.key:
            self._set_icon()

    # ---------- 操作 ----------
    def _submit(self, action: str) -> None:
        if not self.pkg:
            return
        if action == "uninstall" and not self._installed:
            toast(self.window(), "未检测到已安装版本，卸载可能失败", "warn")
        try:
            task = self.ctx.tasks.submit(
                self.pkg, action, version=self.pkg.version if action == "upgrade" else ""
            )
        except Exception as exc:
            toast(self.window(), f"任务创建失败：{exc}", "error")
            return
        self._bind_task(task.tid)
        label = {"install": "安装", "upgrade": "升级", "uninstall": "卸载"}.get(action, action)
        toast(self.window(), f"已加入任务队列：{self.pkg.name}（{label}）", "ok")

    def _bind_task(self, tid: str) -> None:
        self._task_id = tid
        task = self.ctx.tasks.task(tid)
        if task:
            self.progress_card.show()
            self._render_task(task)

    def _on_task_changed(self, tid: str) -> None:
        if tid != self._task_id or not self.pkg:
            return
        task = self.ctx.tasks.task(tid)
        if not task:
            return
        self.progress_card.show()
        self._render_task(task)

    def _render_task(self, task) -> None:
        if task.status == QUEUED:
            self.prog_bar.setRange(0, 0)
            self.prog_percent.setText("排队中")
            self.prog_msg.setText("等待其他任务完成…")
            self.prog_speed.setText("")
            self.install_btn.setEnabled(False)
            return
        if task.status == RUNNING:
            self.install_btn.setEnabled(False)
            if task.percent < 0:
                self.prog_bar.setRange(0, 0)
                self.prog_percent.setText("处理中")
            else:
                self.prog_bar.setRange(0, 100)
                self.prog_bar.setValue(task.percent)
                self.prog_percent.setText(f"{task.percent}%")
            self.prog_speed.setText(human_bytes(task.speed) + "/s" if task.speed else "")
            self.prog_msg.setText(task.message or "正在执行安装程序…")
            return
        self.install_btn.setEnabled(True)
        if task.status == SUCCESS:
            self.prog_bar.setRange(0, 100)
            self.prog_bar.setValue(100)
            self.prog_percent.setText("完成")
            self.prog_speed.setText("")
            self.prog_msg.setText("安装完成，可回到桌面使用该软件。")
            self.prog_bar.setProperty("state", "success")
        else:
            self.prog_bar.setRange(0, 100)
            self.prog_bar.setValue(100)
            self.prog_bar.setProperty("state", "failed")
            self.prog_percent.setText("失败" if task.status == "failed" else "已取消")
            self.prog_speed.setText("")
            self.prog_msg.setText(task.message)
        self.prog_bar.style().unpolish(self.prog_bar)
        self.prog_bar.style().polish(self.prog_bar)

    def _on_task_log(self, tid: str, line: str) -> None:
        if tid == self._task_id:
            self.log_view.appendPlainText(line)

    def _toggle_log(self) -> None:
        visible = not self.log_view.isVisible()
        self.log_view.setVisible(visible)
        self.log_toggle.setText("收起日志" if visible else "查看日志")
        if visible:
            task = self.ctx.tasks.task(self._task_id)
            if task and self.log_view.toPlainText() != task.log:
                self.log_view.setPlainText(task.log)

    def _copy_command(self) -> None:
        if not self.pkg:
            return
        source = self.ctx.sources.get(self.pkg.source)
        if not source:
            return
        try:
            command = source.preview_command(self.pkg)
        except Exception as exc:
            toast(self.window(), f"无法生成命令：{exc}", "error")
            return
        QApplication.clipboard().setText(command)
        toast(self.window(), "安装命令已复制到剪贴板", "ok")

    def _open_homepage(self) -> None:
        if not self.pkg:
            return
        url = self.pkg.homepage
        if not url and self.pkg.source == "msstore":
            url = f"https://apps.microsoft.com/detail/{self.pkg.id}"
        if not url:
            toast(self.window(), "该软件没有提供官方链接", "warn")
            return
        QDesktopServices.openUrl(QUrl(url))