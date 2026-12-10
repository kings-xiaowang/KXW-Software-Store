"""界面层共享上下文。"""

from __future__ import annotations

from dataclasses import dataclass

from ..db import Database
from ..icons import IconProvider
from ..installer import TaskManager
from ..config import Settings
from ..sources.base import SourceBase


@dataclass
class AppContext:
    settings: Settings
    db: Database
    sources: dict[str, SourceBase]
    icons: IconProvider
    tasks: TaskManager

    def enabled_sources(self) -> list[SourceBase]:
        return [
            source
            for key, source in self.sources.items()
            if self.settings.is_source_enabled(key)
        ]

    def all_sources(self) -> list[SourceBase]:
        return list(self.sources.values())