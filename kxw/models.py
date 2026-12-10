"""数据模型：软件包、任务、安装记录。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict, replace

from .utils import classify


@dataclass
class Package:
    """跨软件源统一的软件包描述。"""

    id: str
    name: str
    source: str
    version: str = ""
    description: str = ""
    publisher: str = ""
    homepage: str = ""
    license: str = ""
    icon_url: str = ""
    tags: tuple = ()
    category: str = ""
    size: str = ""
    extra: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.id = str(self.id or "").strip()
        self.name = (self.name or self.id).strip()
        if not self.category:
            self.category = classify(self.name, self.description, self.tags)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"

    @property
    def letter(self) -> str:
        for ch in self.name:
            if ch.strip():
                return ch.upper()
        return "?"

    def merged(self, **kwargs) -> "Package":
        data = {k: v for k, v in kwargs.items() if v not in (None, "")}
        return replace(self, **data)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["tags"] = list(self.tags)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Package":
        data = dict(data or {})
        data.pop("key", None)
        data.pop("letter", None)
        if isinstance(data.get("tags"), list):
            data["tags"] = tuple(data["tags"])
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in allowed})


# ---- 任务状态 ----
QUEUED = "queued"
RUNNING = "running"
SUCCESS = "success"
FAILED = "failed"
CANCELLED = "cancelled"
SKIPPED = "skipped"


@dataclass
class Task:
    tid: str
    name: str
    pkg_id: str
    source: str
    version: str
    action: str = "install"  # install / upgrade / uninstall
    status: str = QUEUED
    percent: int = -1  # -1 表示未知（进度不确定）
    speed: float = 0.0  # 字节/秒
    message: str = "等待执行"
    log: str = ""
    command: str = ""
    created: float = field(default_factory=time.time)
    started: float = 0.0
    ended: float = 0.0

    def snapshot(self) -> dict:
        return {
            "tid": self.tid,
            "name": self.name,
            "pkg_id": self.pkg_id,
            "source": self.source,
            "version": self.version,
            "action": self.action,
            "status": self.status,
            "percent": self.percent,
            "speed": self.speed,
            "message": self.message,
            "command": self.command,
            "created": self.created,
            "started": self.started,
            "ended": self.ended,
        }

    @property
    def duration(self) -> float:
        end = self.ended or time.time()
        return max(0.0, end - (self.started or self.created))


ACTION_LABELS = {"install": "安装", "upgrade": "升级", "uninstall": "卸载"}

STATUS_LABELS = {
    QUEUED: "排队中",
    RUNNING: "进行中",
    SUCCESS: "已完成",
    FAILED: "失败",
    CANCELLED: "已取消",
    SKIPPED: "已跳过",
}