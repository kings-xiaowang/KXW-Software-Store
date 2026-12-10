"""应用入口：日志、异常兜底、主题与依赖装配。"""

from __future__ import annotations

import logging
import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from .config import APP_NAME, APP_VERSION, LOG_DIR, ORG_NAME, Settings, DATA_DIR
from .db import Database
from .icons import IconProvider
from .installer import TaskManager
from .sources import build_sources
from .theme import qss
from .ui.context import AppContext
from .ui.main_window import MainWindow

LOGGER = logging.getLogger("kxw")


def setup_logging() -> None:
    log_file = LOG_DIR / "app.log"
    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    LOGGER.info("启动 %s v%s", APP_NAME, APP_VERSION)


def _set_app_user_model_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KXW.SoftwareStore.1")
    except Exception:
        pass


def install_excepthook() -> None:
    def hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        LOGGER.error("未捕获异常:\n%s", text)
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(
                None,
                "KXW SOFTWARE STORE 发生错误",
                f"{exc_value}\n\n详细信息已写入日志：\n{LOG_DIR / 'app.log'}",
            )

    sys.excepthook = hook


def run(argv: list[str] | None = None) -> int:
    setup_logging()
    _set_app_user_model_id()
    install_excepthook()

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI")
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(qss())

    settings = Settings()
    database = Database()
    sources = build_sources(settings)
    icons = IconProvider()
    tasks = TaskManager(settings, database, sources)
    ctx = AppContext(settings, database, sources, icons, tasks)

    window = MainWindow(ctx)
    window.show()
    LOGGER.info("界面已加载，数据目录 %s", DATA_DIR)
    code = app.exec()
    database.close()
    return code