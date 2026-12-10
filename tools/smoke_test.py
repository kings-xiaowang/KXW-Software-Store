"""离屏冒烟测试：验证界面可构建、主题无语法错误。

用法：python tools/smoke_test.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from kxw.config import Settings  # noqa: E402
from kxw.db import Database  # noqa: E402
from kxw.icons import IconProvider  # noqa: E402
from kxw.installer import TaskManager  # noqa: E402
from kxw.sources import build_sources  # noqa: E402
from kxw.theme import qss  # noqa: E402
from kxw.ui.context import AppContext  # noqa: E402
from kxw.ui.main_window import MainWindow  # noqa: E402

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(qss())

settings = Settings()
db = Database()
sources = build_sources(settings)
ctx = AppContext(settings, db, sources, IconProvider(), TaskManager(settings, db, sources))
window = MainWindow(ctx)
window.show()
window.switch_page(2)
window.switch_page(3)
window.switch_page(4)
window.switch_page(5)
window.switch_page(0)
QTimer.singleShot(1200, app.quit)
app.exec()
print("SMOKE OK")