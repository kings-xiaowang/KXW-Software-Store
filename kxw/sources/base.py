"""软件源基类：统一搜索 / 详情 / 升级 / 安装命令的接口。"""

from __future__ import annotations

import threading

from ..models import Package


class SourceError(RuntimeError):
    """软件源调用失败（带可读原因，用于搜索诊断）。"""


class SourceBase:
    key: str = ""
    label: str = ""
    accent: str = "#2E7BFF"
    glyph: str = ""
    install_hint: str = ""
    description: str = ""

    def __init__(self, settings=None):
        self.settings = settings
        self._status: tuple[str, str] | None = None
        self._lock = threading.Lock()

    # ---------- 状态 ----------
    def status(self) -> tuple[str, str]:
        """返回 (state, message)，state ∈ ready / degraded / missing。"""
        with self._lock:
            if self._status is None:
                self._status = self._detect()
            return self._status

    def refresh_status(self) -> tuple[str, str]:
        with self._lock:
            self._status = None
        return self.status()

    @property
    def ready(self) -> bool:
        return self.status()[0] != "missing"

    def _detect(self) -> tuple[str, str]:
        return ("ready", "可用")

    # ---------- 能力 ----------
    def search(self, query: str, limit: int = 30) -> list[Package]:
        raise NotImplementedError

    def detail(self, pkg: Package) -> Package:
        return pkg

    def outdated(self) -> list[dict]:
        return []

    def install_cmd(self, pkg: Package) -> list[str]:
        raise NotImplementedError

    def upgrade_cmd(self, pkg: Package) -> list[str]:
        return self.install_cmd(pkg)

    def uninstall_cmd(self, pkg: Package) -> list[str]:
        raise NotImplementedError

    def installed_version(self, pkg: Package) -> str:
        return ""

    def preview_command(self, pkg: Package) -> str:
        try:
            return " ".join(self.install_cmd(pkg))
        except Exception:
            return ""