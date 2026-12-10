"""软件源注册表。"""

from __future__ import annotations

from ..config import Settings
from .base import SourceBase, SourceError
from .choco import ChocoSource
from .scoop import ScoopSource
from .winget import MsStoreSource, WingetSource

SOURCE_CLASSES = [WingetSource, MsStoreSource, ChocoSource, ScoopSource]


def build_sources(settings: Settings) -> dict[str, SourceBase]:
    return {cls.key: cls(settings) for cls in SOURCE_CLASSES}


__all__ = ["SourceBase", "SourceError", "build_sources", "SOURCE_CLASSES"]