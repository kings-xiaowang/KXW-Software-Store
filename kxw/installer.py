"""安装/升级/卸载任务调度：真实子进程 + 实时进度与下载速度。"""

from __future__ import annotations

import os
import re
import threading
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Callable, Iterable

from PySide6.QtCore import QObject, QThread, Signal

from . import proc
from .db import Database
from .models import (
    ACTION_LABELS,
    CANCELLED,
    FAILED,
    QUEUED,
    RUNNING,
    SUCCESS,
    Package,
    Task,
)
from .sources.base import SourceBase
from .utils import clean_line, human_bytes, human_speed, short_text

_PCT_RE = re.compile(r"(\d{1,3})\s*%")
_SIZE_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(B|KB|MB|GB)\s*/\s*(\d+(?:[.,]\d+)?)\s*(B|KB|MB|GB)", re.I
)
_UNITS = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}


def _to_bytes(value: str, unit: str) -> float:
    try:
        number = float(str(value).replace(",", "."))
    except ValueError:
        return 0.0
    return number * _UNITS.get(unit.upper(), 1)


def _is_winget(argv: list[str]) -> bool:
    return bool(argv) and "winget" in str(argv[0]).lower()


def parse_progress(line: str) -> tuple[int, float, str]:
    """从一行输出里解析 (百分比, 已下载字节, 描述)。"""
    match = _SIZE_RE.search(line)
    if match:
        done = _to_bytes(match.group(1), match.group(2))
        total = _to_bytes(match.group(3), match.group(4))
        if total > 0:
            pct = max(0, min(100, int(done / total * 100)))
            return pct, done, f"{human_bytes(done)} / {human_bytes(total)}"
    match = _PCT_RE.search(line)
    if match:
        return max(0, min(100, int(match.group(1)))), 0.0, ""
    return -1, 0.0, ""


class DownloadWatcher(threading.Thread):
    """winget 在管道模式下不打印进度条，这里监控临时下载目录估算真实速度。

    只统计本次任务开始后写入的安装包文件（.msi/.exe/.msix 等），
    若能拿到远端 Content-Length，还会换算成百分比。
    """

    _SUFFIXES = (".tmp", ".msi", ".exe", ".msix", ".appx", ".zip", ".7z", ".bin", ".part")

    def __init__(self, callback: Callable[[float, float, float, int], None], url: str = ""):
        super().__init__(daemon=True)
        self._callback = callback
        self._halt = threading.Event()
        self._url = url
        self._total = 0.0
        self._t0 = time.time()
        self._last_bytes = 0.0
        self._last_time = self._t0
        self._dirs: list[Path] = []
        self._flat: list[Path] = []
        try:
            for base in {os.environ.get("TEMP"), os.environ.get("TMP"),
                         os.environ.get("LOCALAPPDATA", "") and
                         str(Path(os.environ["LOCALAPPDATA"]) / "Temp")}:
                if not base:
                    continue
                root = Path(base)
                if not root.is_dir():
                    continue
                self._flat.append(root)
                for child in root.glob("WinGet*"):
                    if child.is_dir():
                        self._dirs.append(child)
        except Exception:
            pass

    # ---------- 大小统计 ----------
    def _scan(self) -> float:
        total = 0.0
        cutoff = self._t0 - 5
        for directory in self._dirs:
            try:
                for item in directory.rglob("*"):
                    if not item.is_file():
                        continue
                    try:
                        stat = item.stat()
                    except OSError:
                        continue
                    if stat.st_mtime >= cutoff:
                        total += stat.st_size
            except Exception:
                continue
        for directory in self._flat:
            try:
                for item in directory.iterdir():
                    if not item.is_file() or item.suffix.lower() not in self._SUFFIXES:
                        continue
                    try:
                        stat = item.stat()
                    except OSError:
                        continue
                    if stat.st_mtime >= cutoff:
                        total += stat.st_size
            except Exception:
                continue
        return total

    def _head_size(self) -> float:
        if not self._url.lower().startswith("http"):
            return 0.0
        try:
            request = urllib.request.Request(
                self._url, method="HEAD", headers={"User-Agent": "KXW-Store/1.0"}
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                return float(response.headers.get("Content-Length") or 0)
        except Exception:
            return 0.0

    def run(self) -> None:  # noqa: D401
        self._total = self._head_size()
        while not self._halt.wait(0.6):
            size = self._scan()
            now = time.time()
            delta_t = max(0.2, now - self._last_time)
            speed = max(0.0, (size - self._last_bytes) / delta_t)
            if size > self._last_bytes:
                smooth = speed if self._last_bytes == 0 else speed * 0.5 + getattr(self, "_speed", 0.0) * 0.5
                self._speed = smooth
            self._last_bytes, self._last_time = size, now
            percent = -1
            if self._total > 0 and size > 0:
                percent = max(0, min(99, int(size / self._total * 100)))
            try:
                self._callback(size, self._total, getattr(self, "_speed", 0.0), percent)
            except Exception:
                pass

    def stop(self) -> None:
        self._halt.set()


class InstallRunner(QThread):
    """执行单个任务，把输出逐行解析为进度。"""

    progressed = Signal(str, int, float)  # tid, percent, speed
    message = Signal(str, str)
    logged = Signal(str, str)
    completed = Signal(str, str, str)  # tid, status, message

    def __init__(self, task: Task, argv: list[str], parent=None):
        super().__init__(parent)
        self.task = task
        self.argv = argv
        self._proc = None
        self._cancelled = False
        self._watcher: DownloadWatcher | None = None

    def cancel(self) -> None:
        self._cancelled = True
        self._stop_watcher()
        if self._proc is not None:
            proc.kill_tree(self._proc)

    # ---------- 下载监控 ----------
    def _start_watcher(self, url: str) -> None:
        if self._watcher is not None:
            return

        def on_update(size: float, total: float, speed: float, percent: int) -> None:
            if self._cancelled:
                return
            self.progressed.emit(self.task.tid, percent, speed)
            if size > 0:
                text = f"下载中 {human_bytes(size)}"
                if total > 0:
                    text += f" / {human_bytes(total)}"
                self.message.emit(self.task.tid, text)

        self._watcher = DownloadWatcher(on_update, url)
        self._watcher.start()

    def _stop_watcher(self) -> None:
        if self._watcher is not None:
            try:
                self._watcher.stop()
            except Exception:
                pass
            self._watcher = None

    def _emit_line(self, line: str, last: dict) -> None:
        line = clean_line(line)
        if not line.strip():
            return
        self.logged.emit(self.task.tid, line)
        download = re.search(r"(https?://\S+)", line)
        if download and "download" in line.lower() and self._watcher is None:
            self._start_watcher(download.group(1))
        percent, done, desc = parse_progress(line)
        now = time.time()
        if done > 0:
            prev_bytes = last.get("bytes", 0.0)
            prev_time = last.get("time", now)
            delta_t = max(1e-3, now - prev_time)
            delta_b = max(0.0, done - prev_bytes)
            speed = delta_b / delta_t
            if delta_b > 0:
                smooth = last.get("speed", 0.0) * 0.6 + speed * 0.4
                last["speed"] = smooth
            last["bytes"], last["time"] = done, now
            self.progressed.emit(self.task.tid, percent, last.get("speed", 0.0))
        elif percent >= 0:
            self.progressed.emit(self.task.tid, percent, last.get("speed", 0.0))
        if desc:
            self.message.emit(self.task.tid, f"下载中 {desc}")

    def run(self) -> None:  # noqa: D401
        last: dict = {"bytes": 0.0, "time": time.time(), "speed": 0.0}
        tail: list[str] = []
        try:
            self._proc = proc.popen(self.argv)
        except Exception as exc:
            self.completed.emit(self.task.tid, FAILED, f"无法启动命令：{exc}")
            return
        if _is_winget(self.argv):
            self._start_watcher("")
        stream = self._proc.stdout
        buffer = b""
        try:
            while True:
                chunk = stream.read(256)
                if not chunk:
                    break
                buffer += chunk
                parts = re.split(rb"[\r\n]", buffer)
                buffer = parts.pop()
                for raw in parts:
                    if not raw.strip():
                        continue
                    text = proc.decode(raw)
                    self._emit_line(text, last)
                    if len(clean_line(text).strip()) > 1:
                        tail.append(clean_line(text).strip())
                        tail[:] = tail[-40:]
                if self._cancelled:
                    break
            if buffer.strip():
                self._emit_line(proc.decode(buffer), last)
        except Exception as exc:
            self._stop_watcher()
            self.completed.emit(self.task.tid, FAILED, f"读取输出失败：{exc}")
            return
        try:
            code = self._proc.wait(timeout=30)
        except Exception:
            code = -1
        self._stop_watcher()
        if self._cancelled:
            self.completed.emit(self.task.tid, CANCELLED, "任务已取消")
            return
        if code == 0:
            self.progressed.emit(self.task.tid, 100, 0.0)
            self.completed.emit(self.task.tid, SUCCESS, "执行成功")
            return
        message = self._diagnose(code, tail)
        self.completed.emit(self.task.tid, FAILED, message)

    @staticmethod
    def _diagnose(code: int, tail: list[str]) -> str:
        text = " ".join(tail)[-600:]
        low = text.lower()
        if "administrator" in low or "elevat" in low or "管理员" in text or "拒绝访问" in text:
            return "需要管理员权限：请以管理员身份运行本程序后重试"
        if "hash" in low and "mismatch" in low:
            return "安装包哈希校验失败，可能被网络代理篡改，请稍后重试"
        if "network" in low or "无法解析" in text or "0x80072" in low:
            return "网络异常：无法连接到软件源，请检查网络或代理设置"
        if "no applicable installer" in low or "未找到适用的安装程序" in text:
            return "当前系统架构/版本没有匹配的安装包"
        if "already installed" in low or "已安装" in text:
            return "该软件已安装（或安装器认为无需重复安装）"
        last = next((line for line in reversed(tail) if len(line) > 6), "")
        return short_text(last or f"命令失败，退出码 {code}", 260)


class TaskManager(QObject):
    task_changed = Signal(str)
    task_log = Signal(str, str)
    task_finished = Signal(str, str)

    def __init__(self, settings, db: Database, sources: dict[str, SourceBase], parent=None):
        super().__init__(parent)
        self.settings = settings
        self.db = db
        self.sources = sources
        self._tasks: dict[str, Task] = {}
        self._runners: dict[str, InstallRunner] = {}
        self._packages: dict[str, Package] = {}
        self._order: list[str] = []

    # ---------- 查询 ----------
    def tasks(self) -> list[Task]:
        return [self._tasks[tid] for tid in self._order if tid in self._tasks]

    def task(self, tid: str) -> Task | None:
        return self._tasks.get(tid)

    def running_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == RUNNING)

    # ---------- 提交 ----------
    def submit(self, pkg: Package, action: str = "install", version: str = "") -> Task:
        tid = uuid.uuid4().hex[:10]
        task = Task(
            tid=tid,
            name=pkg.name or pkg.id,
            pkg_id=pkg.id,
            source=pkg.source,
            version=version or pkg.version,
            action=action,
        )
        self._tasks[tid] = task
        self._packages[tid] = pkg
        self._order.append(tid)
        self.task_changed.emit(tid)
        self._pump()
        return task

    def _build_argv(self, task: Task) -> list[str]:
        source = self.sources.get(task.source)
        if source is None:
            raise RuntimeError(f"未知软件源：{task.source}")
        pkg = self._packages.get(task.tid) or Package(
            id=task.pkg_id, name=task.name, source=task.source, version=task.version
        )
        if task.action == "upgrade":
            return source.upgrade_cmd(pkg)
        if task.action == "uninstall":
            return source.uninstall_cmd(pkg)
        return source.install_cmd(pkg)

    def _pump(self) -> None:
        limit = int(self.settings.get("max_parallel_tasks", 2) or 2)
        for task in self.tasks():
            if self.running_count() >= limit:
                break
            if task.status != QUEUED:
                continue
            self._start(task)

    def _start(self, task: Task) -> None:
        try:
            argv = self._build_argv(task)
        except Exception as exc:
            task.status = FAILED
            task.message = str(exc)
            task.ended = time.time()
            task.log += f"\n[错误] {exc}\n"
            self.task_changed.emit(task.tid)
            self._record(task)
            self.task_finished.emit(task.tid, task.status)
            return
        task.command = " ".join(argv)
        task.status = RUNNING
        task.started = time.time()
        task.message = "正在启动安装程序…"
        task.log += f"$ {task.command}\n"
        self.task_changed.emit(task.tid)

        runner = InstallRunner(task, argv, self)
        runner.progressed.connect(self._on_progress)
        runner.message.connect(self._on_message)
        runner.logged.connect(self._on_log)
        runner.completed.connect(self._on_completed)
        runner.finished.connect(lambda r=runner: self._cleanup(r))
        self._runners[task.tid] = runner
        runner.start()

    def _cleanup(self, runner: InstallRunner) -> None:
        self._runners.pop(runner.task.tid, None)
        runner.deleteLater()

    # ---------- 回调 ----------
    def _on_progress(self, tid: str, percent: int, speed: float) -> None:
        task = self._tasks.get(tid)
        if not task or task.status != RUNNING:
            return
        if percent >= 0:
            task.percent = max(task.percent, percent)
        task.speed = speed
        self.task_changed.emit(tid)

    def _on_message(self, tid: str, message: str) -> None:
        task = self._tasks.get(tid)
        if not task:
            return
        task.message = message
        self.task_changed.emit(tid)

    def _on_log(self, tid: str, line: str) -> None:
        task = self._tasks.get(tid)
        if not task:
            return
        task.log = (task.log + line + "\n")[-20000:]
        self.task_log.emit(tid, line)

    def _on_completed(self, tid: str, status: str, message: str) -> None:
        task = self._tasks.get(tid)
        if not task:
            return
        task.status = status
        task.message = message
        task.ended = time.time()
        if status == SUCCESS:
            task.percent = 100
        task.log += f"[{status}] {message}\n"
        self.task_changed.emit(tid)
        self._record(task)
        self.task_finished.emit(tid, status)
        self._pump()

    def _record(self, task: Task) -> None:
        try:
            self.db.add_record(
                name=task.name,
                pkg_id=task.pkg_id,
                source=task.source,
                version=task.version,
                action=ACTION_LABELS.get(task.action, task.action),
                status="success" if task.status == SUCCESS else task.status,
                message=task.message,
            )
        except Exception:
            pass

    # ---------- 控制 ----------
    def cancel(self, tid: str) -> None:
        task = self._tasks.get(tid)
        if not task:
            return
        if task.status == QUEUED:
            task.status = CANCELLED
            task.message = "已取消"
            task.ended = time.time()
            self.task_changed.emit(tid)
            self._record(task)
            self.task_finished.emit(tid, task.status)
            return
        runner = self._runners.get(tid)
        if runner:
            task.message = "正在取消…"
            self.task_changed.emit(tid)
            runner.cancel()

    def retry(self, tid: str) -> str | None:
        task = self._tasks.get(tid)
        if not task or task.status in (RUNNING, QUEUED):
            return None
        task.status = QUEUED
        task.percent = -1
        task.speed = 0.0
        task.message = "重新排队"
        task.log = ""
        task.ended = 0.0
        self.task_changed.emit(tid)
        self._pump()
        return tid

    def remove(self, tid: str) -> None:
        task = self._tasks.get(tid)
        if not task:
            return
        if task.status == RUNNING:
            return
        self._tasks.pop(tid, None)
        self._packages.pop(tid, None)
        if tid in self._order:
            self._order.remove(tid)

    def clear_finished(self) -> None:
        for task in list(self.tasks()):
            if task.status in (SUCCESS, FAILED, CANCELLED):
                self.remove(task.tid)


def format_speed(speed: float) -> str:
    return human_speed(speed)