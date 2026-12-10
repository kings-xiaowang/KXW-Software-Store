"""生成应用图标（PNG + ICO），供窗口图标和 PyInstaller 打包使用。

用法：python assets/make_icon.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
)

OUT = Path(__file__).resolve().parent


def render(size: int) -> QImage:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#2E7BFF"))
    grad.setColorAt(1.0, QColor("#46C8FF"))
    radius = size * 0.22
    painter.setBrush(grad)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(0, 0, size, size, radius, radius)

    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.5))
    font.setWeight(QFont.Black)
    painter.setFont(font)
    painter.setPen(QColor(255, 255, 255, 245))
    painter.drawText(pix.rect(), Qt.AlignCenter, "K")
    painter.end()
    return pix.toImage()


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])
    image = render(256)
    png_path = OUT / "app.png"
    image.save(str(png_path), "PNG")

    ico_path = OUT / "app.ico"
    # Qt 的 ICO 写入插件一次只写一个尺寸，用 256px 作为主图标
    saved = image.save(str(ico_path), "ICO")
    if not saved:
        print("ICO 写入失败，可安装 Pillow 后执行：pip install pillow")
    print(f"已生成：{png_path}")
    if saved:
        print(f"已生成：{ico_path}")
    del app


if __name__ == "__main__":
    main()