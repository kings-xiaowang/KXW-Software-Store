"""全局配置、路径与用户设置的持久化。"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

APP_NAME = "KXW SOFTWARE STORE"
APP_SHORT = "KXW STORE"
APP_VERSION = "1.0.0"
ORG_NAME = "KXW"


def _data_dir() -> Path:
    root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    path = Path(root) / "KXWStore"
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = _data_dir()
CONFIG_PATH = DATA_DIR / "config.json"
DB_PATH = DATA_DIR / "store.db"
ICON_DIR = DATA_DIR / "icons"
LOG_DIR = DATA_DIR / "logs"
for _p in (ICON_DIR, LOG_DIR):
    _p.mkdir(parents=True, exist_ok=True)

CATEGORIES = [
    "全部",
    "开发工具",
    "浏览器",
    "办公效率",
    "系统工具",
    "媒体影音",
    "通讯社交",
    "设计创作",
    "安全防护",
    "游戏娱乐",
    "运行环境",
    "其他",
]

DEFAULT_SETTINGS: dict = {
    "enabled_sources": ["winget", "msstore", "choco"],
    "max_parallel_tasks": 2,
    "window_size": [1360, 880],
    "last_query": "",
    "category": "全部",
    "show_log_panel": True,
}


class Settings:
    """轻量 JSON 设置存储，线程安全。"""

    def __init__(self, path: Path = CONFIG_PATH):
        self._path = path
        self._lock = threading.RLock()
        self._data: dict = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> None:
        try:
            if self._path.exists():
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged = dict(DEFAULT_SETTINGS)
                    merged.update(raw)
                    self._data = merged
        except Exception:
            self._data = dict(DEFAULT_SETTINGS)

    def save(self) -> None:
        with self._lock:
            try:
                tmp = self._path.with_suffix(".tmp")
                tmp.write_text(
                    json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                tmp.replace(self._path)
            except Exception:
                pass

    def get(self, key: str, default=None):
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value) -> None:
        with self._lock:
            self._data[key] = value

    # ---- 软件源开关 ----
    def enabled_sources(self) -> list[str]:
        value = self.get("enabled_sources") or []
        return [str(v) for v in value]

    def is_source_enabled(self, key: str) -> bool:
        return key in self.enabled_sources()

    def set_source_enabled(self, key: str, enabled: bool) -> None:
        sources = self.enabled_sources()
        if enabled and key not in sources:
            sources.append(key)
        elif not enabled and key in sources:
            sources.remove(key)
        self.set("enabled_sources", sources)
        self.save()