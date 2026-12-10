"""离屏截图：用于检查界面布局。

用法：python tools/screenshot.py [输出目录]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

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

out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "shots"
out_dir.mkdir(parents=True, exist_ok=True)

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(qss())

settings = Settings()
db = Database()
sources = build_sources(settings)
ctx = AppContext(settings, db, sources, IconProvider(), TaskManager(settings, db, sources))
window = MainWindow(ctx)
window.resize(1440, 900)
window.show()

shots = []


def grab(name: str) -> None:
    path = out_dir / f"{name}.png"
    window.grab().save(str(path))
    shots.append(path)


def step1() -> None:
    grab("01_home")
    window.search_input.setText("vscode")
    window.do_search()
    QTimer.singleShot(8000, step2)


def step2() -> None:
    grab("02_search")
    window.open_detail(window.discover.all_packages[0])
    QTimer.singleShot(6000, step3)


def step3() -> None:
    grab("03_detail")
    window.switch_page(5)
    QTimer.singleShot(3500, step4)


def step4() -> None:
    grab("04_sources")
    window.switch_page(2)
    QTimer.singleShot(200, step5)


def step5() -> None:
    grab("05_updates")
    window.switch_page(3)
    QTimer.singleShot(400, step6)


def step6() -> None:
    grab("06_tasks")
    window.switch_page(4)
    QTimer.singleShot(400, step7)


def step7() -> None:
    grab("07_records")
    print("\n".join(str(p) for p in shots))
    app.quit()


QTimer.singleShot(1200, step1)
app.exec()
