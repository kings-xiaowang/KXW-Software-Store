"""软件图标：远程图标下载 + 磁盘缓存 + 渐变字母兜底。"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)

from . import proc
from .async_utils import run_async
from .config import ICON_DIR
from .models import Package

_GRADIENTS = [
    ("#2E7BFF", "#58D3FF"),
    ("#3B5BFF", "#7C4DFF"),
    ("#0EA5E9", "#22D3EE"),
    ("#1D4ED8", "#3B82F6"),
    ("#6D28D9", "#2563EB"),
    ("#0F766E", "#22D3EE"),
]


def _hash_int(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def letter_pixmap(pkg: Package, size: int = 96) -> QPixmap:
    """生成科技风渐变字母图标（无远程图标时的兜底，保证卡片永远有视觉主体）。"""
    key = pkg.source + ":" + pkg.id
    start, end = _GRADIENTS[_hash_int(key) % len(_GRADIENTS)]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(0, 0, size, size)

    grad = QLinearGradient(QPointF(0, 0), QPointF(size, size))
    grad.setColorAt(0.0, QColor(start))
    grad.setColorAt(1.0, QColor(end))
    painter.setPen(Qt.NoPen)
    painter.setBrush(grad)
    radius = size * 0.28
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    # 右上角高光，增加玻璃质感
    glow = QRadialGradient(QPointF(size * 0.78, size * 0.2), size * 0.7)
    glow.setColorAt(0.0, QColor(255, 255, 255, 70))
    glow.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(glow)
    painter.drawRoundedRect(rect, radius, radius)

    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(int(size * 0.46))
    font.setWeight(QFont.Bold)
    painter.setFont(font)
    painter.setPen(QPen(QColor(255, 255, 255, 240)))
    painter.drawText(rect, Qt.AlignCenter, pkg.letter)
    painter.end()
    return pm


class IconProvider(QObject):
    """异步加载图标后通知界面刷新。"""

    icon_ready = Signal(str)  # package key

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmaps: dict[str, QPixmap] = {}
        self._inflight: set[str] = set()

    def cached(self, pkg: Package) -> QPixmap | None:
        return self._pixmaps.get(pkg.key)

    def request(self, pkg: Package) -> None:
        key = pkg.key
        if key in self._pixmaps or key in self._inflight or not pkg.icon_url:
            return
        cache_path = ICON_DIR / (hashlib.sha1(key.encode("utf-8")).hexdigest() + ".img")
        if cache_path.exists() and cache_path.stat().st_size > 64:
            pix = QPixmap(str(cache_path))
            if not pix.isNull():
                self._pixmaps[key] = pix
                self.icon_ready.emit(key)
                return

        url = pkg.icon_url
        self._inflight.add(key)

        def work() -> bytes:
            request = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 KXW-Store"}
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                data = response.read(3 * 1024 * 1024)
            return data

        def done(data, key=key, cache_path=cache_path):
            self._inflight.discard(key)
            if not data or len(data) < 64:
                return
            pix = QPixmap()
            if not pix.loadFromData(data):
                return
            self._pixmaps[key] = pix
            try:
                cache_path.write_bytes(data)
            except Exception:
                pass
            self.icon_ready.emit(key)

        def failed(message, key=key):
            self._inflight.discard(key)

        run_async(work, done, failed)


__all__ = ["IconProvider", "letter_pixmap", "proc", "Path"]