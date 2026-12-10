"""全量软件目录：分字母抓取 WinGet 索引，本地缓存后秒开。

winget 没有 “列出全部” 的命令，但对单字母查询会返回该字母命中的完整结果集
（实测单字母约 1.5 万条）。因此用 a-z + 0-9 并发检索再做并集去重，
即可得到社区源的几乎全部软件包。
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from . import proc
from .config import DATA_DIR
from .models import Package
from .sources.winget import WingetSource

CACHE_PATH = DATA_DIR / "catalog.json"
CHARS = list("abcdefghijklmnopqrstuvwxyz") + [str(d) for d in range(10)]
WORKERS = 6
CACHE_TTL = 6 * 3600  # 6 小时内不重复全量抓取


def load_cache() -> list[Package]:
    """读取本地全量缓存，失败返回空列表。"""
    try:
        if not CACHE_PATH.exists():
            return []
        raw = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        rows = raw.get("packages") or []
        source = raw.get("source") or "winget"
        packages: list[Package] = []
        for row in rows:
            try:
                pid, name, version, category = row
            except (TypeError, ValueError):
                continue
            packages.append(
                Package(
                    id=pid,
                    name=name or pid,
                    source=source,
                    version=version or "",
                    category=category or "",
                )
            )
        return packages
    except Exception:
        return []


def cache_age() -> float:
    try:
        return time.time() - CACHE_PATH.stat().st_mtime
    except Exception:
        return 1e9


def _save_cache(packages: list[Package]) -> None:
    try:
        rows = [[p.id, p.name, p.version, p.category] for p in packages]
        payload = {
            "version": 1,
            "source": "winget",
            "updated": int(time.time()),
            "count": len(rows),
            "packages": rows,
        }
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE_PATH)
    except Exception:
        pass


class CatalogService(QObject):
    """后台抓取全量目录，分批回传（流式追加，不阻塞界面）。"""

    batch = Signal(object)  # list[Package] 新增的一批
    progress = Signal(int, int)  # 已完成字母数 / 总数
    finished = Signal(int)  # 总条数
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._seen: set[str] = set()
        self._all: list[Package] = []
        self._stopped = False
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    @property
    def count(self) -> int:
        return len(self._all)

    def start(self) -> None:
        if self._running:
            return
        source = WingetSource()
        if not source._exe():  # noqa: SLF001 - 同包内协作
            self.failed.emit("未检测到 winget，无法加载全量目录")
            return
        self._running = True
        self._stopped = False
        threading.Thread(target=self._run, args=(source,), daemon=True).start()

    def stop(self) -> None:
        self._stopped = True

    # ---------- 内部 ----------
    def _grab(self, source: WingetSource, char: str) -> list[Package]:
        exe = source._exe()  # noqa: SLF001
        rc, out = proc.run(
            [
                exe,
                "search",
                "--query",
                char,
                "--source",
                "winget",
                "--accept-source-agreements",
                "--disable-interactivity",
            ],
            timeout=180,
        )
        if rc != 0 and not out:
            return []
        return source._parse_search(out, 1_000_000)  # noqa: SLF001

    def _run(self, source: WingetSource) -> None:
        total = len(CHARS)
        done = 0
        try:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                futures = [pool.submit(self._grab, source, ch) for ch in CHARS]
                for future in futures:
                    if self._stopped:
                        break
                    try:
                        packages = future.result()
                    except Exception:
                        packages = []
                    done += 1
                    fresh: list[Package] = []
                    with self._lock:
                        for pkg in packages:
                            if pkg.key in self._seen:
                                continue
                            self._seen.add(pkg.key)
                            fresh.append(pkg)
                        if fresh:
                            self._all.extend(fresh)
                    self.progress.emit(done, total)
                    if fresh:
                        self.batch.emit(fresh)
        except Exception as exc:  # 兜底：不让后台线程静默死掉
            self.failed.emit(str(exc))
        finally:
            with self._lock:
                snapshot = list(self._all)
            self._running = False
            if not self._stopped and snapshot:
                _save_cache(snapshot)
            self.finished.emit(len(snapshot))
