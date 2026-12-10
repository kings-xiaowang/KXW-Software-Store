"""进程调用封装：可执行文件定位、编码解码、静默执行。"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000

_lock = threading.Lock()
_exe_cache: dict[str, str] = {}


def no_window_flags() -> int:
    return CREATE_NO_WINDOW if os.name == "nt" else 0


def decode(data: bytes) -> str:
    """Windows 控制台输出编码不定，按 UTF-8 → GBK → Latin-1 依次尝试。"""
    if not data:
        return ""
    data = data.replace(b"\x00", b"")
    for enc in ("utf-8", "gb18030", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def resolve_exe(name: str, extra_paths: list[str] | None = None) -> str:
    """定位可执行文件，带缓存，并支持常见安装位置兜底。"""
    key = f"{name}|{';'.join(extra_paths or [])}"
    with _lock:
        if key in _exe_cache:
            return _exe_cache[key]
    found = shutil.which(name) or ""
    if not found:
        for candidate in extra_paths or []:
            if candidate and os.path.isfile(candidate):
                found = candidate
                break
    with _lock:
        _exe_cache[key] = found
    return found


def base_env(extra: dict | None = None) -> dict:
    env = os.environ.copy()
    env.update(
        {
            "NO_COLOR": "1",
            "CLICOLOR": "0",
            "WINGET_DISABLE_INTERACTIVITY": "1",
            "WINGET_ACCEPT_SOURCE_AGREEMENTS": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


def command_argv(exe: str, args: list[str]) -> list[str]:
    """把 .ps1 / .cmd 包装成可以被子进程直接执行的命令行。"""
    low = (exe or "").lower()
    if low.endswith(".ps1"):
        return [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            exe,
            *args,
        ]
    if low.endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", exe, *args]
    return [exe, *args]


def run(argv: list[str], timeout: float = 60.0, cwd: str | None = None) -> tuple[int, str]:
    """同步执行命令，返回 (退出码, 合并后的输出文本)。"""
    if not argv:
        return 127, "命令为空"
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            timeout=timeout,
            cwd=cwd,
            env=base_env(),
            stdin=subprocess.DEVNULL,
            creationflags=no_window_flags(),
        )
    except FileNotFoundError:
        return 127, "未找到可执行文件：%s" % argv[0]
    except subprocess.TimeoutExpired:
        return 124, "命令执行超时（%.0f 秒）" % timeout
    except OSError as exc:
        return 126, "无法启动命令：%s" % exc
    text = decode(proc.stdout)
    if proc.stderr:
        err = decode(proc.stderr).strip()
        if err:
            text = (text + "\n" + err).strip()
    return proc.returncode, text


def popen(argv: list[str], cwd: str | None = None) -> subprocess.Popen:
    return subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        cwd=cwd,
        env=base_env(),
        bufsize=0,
        creationflags=no_window_flags(),
    )


def kill_tree(proc: subprocess.Popen) -> None:
    """结束进程及其子进程（winget 会派生安装器）。"""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                creationflags=no_window_flags(),
                timeout=15,
            )
        else:
            proc.terminate()
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def windows_apps_path(name: str) -> str:
    root = os.environ.get("LOCALAPPDATA", "")
    return str(Path(root) / "Microsoft" / "WindowsApps" / name) if root else ""