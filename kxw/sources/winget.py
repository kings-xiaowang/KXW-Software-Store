"""WinGet 软件源（同时派生 Microsoft Store 源）。"""

from __future__ import annotations

import re
import time

from .. import proc
from ..models import Package
from ..utils import (
    clean_line,
    is_separator,
    looks_like_package_id,
    short_text,
    split_cols,
    store_id_from_text,
)
from .base import SourceBase, SourceError

_HEADER_HINT = ("name", "id")
_SHOW_ALIASES = {
    "version": "version",
    "版本": "version",
    "publisher": "publisher",
    "发布者": "publisher",
    "description": "description",
    "说明": "description",
    "描述": "description",
    "homepage": "homepage",
    "主页": "homepage",
    "license": "license",
    "许可证": "license",
    "标签": "tags",
    "tags": "tags",
    "author": "author",
    "作者": "author",
    "moniker": "moniker",
    "installer url": "installer_url",
    "安装程序 url": "installer_url",
    "installer sha256": "installer_sha256",
    "category": "category",
    "类别": "category",
}


def _find_winget() -> str:
    return proc.resolve_exe(
        "winget",
        [
            proc.windows_apps_path("winget.exe"),
            r"C:\Program Files\WindowsApps\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\winget.exe",
        ],
    )


class WingetSource(SourceBase):
    key = "winget"
    label = "WinGet"
    accent = "#2E7BFF"
    glyph = "W"
    source_arg = "winget"
    description = "微软官方命令行包管理器，覆盖最广的 Windows 软件生态。"
    install_hint = "Windows 11 自带；若缺失可在「应用商店」更新“应用安装程序”。"

    # ---------- 基础 ----------
    def _exe(self) -> str:
        return _find_winget()

    def _detect(self) -> tuple[str, str]:
        exe = self._exe()
        if not exe:
            return "missing", "未检测到 winget.exe，请安装“应用安装程序”"
        rc, out = proc.run([exe, "--version"], timeout=25)
        if rc != 0:
            return "degraded", short_text(out or "winget --version 执行失败", 120)
        version = clean_line(out.splitlines()[0]) if out.strip() else ""
        return "ready", f"已就绪 · {version}".strip(" ·")

    def _base_args(self) -> list[str]:
        return [self._exe(), "--accept-source-agreements", "--disable-interactivity"]

    # ---------- 搜索 ----------
    def search(self, query: str, limit: int = 30) -> list[Package]:
        exe = self._exe()
        if not exe:
            raise SourceError("未检测到 winget，无法搜索")
        query = (query or "").strip()
        if not query:
            return []

        # 包 ID 直查：兼容 Publisher.Product / Store 产品 ID / 完整 Store 链接
        store_id = store_id_from_text(query) if self.key == "msstore" else ""
        candidate = store_id or query
        if store_id or looks_like_package_id(query):
            pkg = self._show(candidate)
            if pkg:
                return [pkg]

        argv = [
            exe,
            "search",
            "--query",
            query,
            "--source",
            self.source_arg,
            "--accept-source-agreements",
            "--disable-interactivity",
        ]
        rc, out = proc.run(argv, timeout=90)
        packages = self._parse_search(out, limit)
        if packages:
            return packages

        lowered = (out or "").lower()
        if rc != 0 and not any(
            hint in lowered for hint in ("no package found", "未找到", "找不到", "no installed")
        ):
            raise SourceError(short_text(clean_line(out), 300) or f"winget 搜索失败（退出码 {rc}）")
        return []

    def _parse_search(self, text: str, limit: int) -> list[Package]:
        packages: list[Package] = []
        started = False
        id_col = ver_col = 0
        for raw in (text or "").splitlines():
            line = clean_line(raw)
            if not line.strip():
                continue
            low = line.lower()
            if not started:
                if "name" in low and ("id" in low or "标识" in line):
                    started = True
                    id_col, ver_col = self._header_cols(line)
                continue
            if is_separator(line):
                continue
            if re.search(r"^[\s\-]*\d+\s+(package|个)", low) or "已找到" in line:
                break
            parsed = self._split_row(line, id_col, ver_col)
            if not parsed:
                continue
            name, pkg_id, version = parsed
            packages.append(
                Package(
                    id=pkg_id,
                    name=name.rstrip("…").strip() or pkg_id,
                    source=self.key,
                    version=version,
                )
            )
            if len(packages) >= limit:
                break
        return packages

    @staticmethod
    def _header_cols(header: str) -> tuple[int, int]:
        """从表头找出 Id / Version 两列的起始位置，避免单空格列被粘在一起。"""
        id_col = ver_col = 0
        for m in re.finditer(r"\S+", header):
            token = m.group().lower()
            if not id_col and token in ("id", "标识"):
                id_col = m.start()
            elif id_col and not ver_col and token in ("version", "版本", "available", "可用"):
                ver_col = m.start()
        return id_col, ver_col

    def _split_row(self, line: str, id_col: int, ver_col: int) -> tuple[str, str, str] | None:
        if id_col and len(line) > id_col:
            name = line[:id_col].strip()
            if ver_col and len(line) > ver_col:
                pkg_id = line[id_col:ver_col].strip()
                tail = line[ver_col:].split()
                version = tail[0] if tail else ""
            else:
                parts = line[id_col:].split()
                pkg_id = parts[0] if parts else ""
                version = " ".join(parts[1:])
            if name and pkg_id and " " not in pkg_id:
                return name, pkg_id, version if re.match(r"^[\div]", version) else ""

        cols = split_cols(line)
        if len(cols) < 2:
            return None
        name, pkg_id = cols[0], cols[1]
        version = cols[2] if len(cols) > 2 else ""
        # msstore 表格里 ID 与版本之间可能只有一个空格，切列时会粘在一起
        if " " in pkg_id:
            head, _, tail = pkg_id.partition(" ")
            if head and not version:
                pkg_id, version = head, tail.strip()
        if not pkg_id or " " in pkg_id:
            return None
        return name, pkg_id, version if re.match(r"^[\div]", version) else ""

    # ---------- 详情 ----------
    def _show(self, pkg_id: str) -> Package | None:
        exe = self._exe()
        if not exe:
            return None
        # winget 在高并发/商店源抖动时会偶发失败，重试一次即可稳定拿到详情
        for attempt in range(2):
            rc, out = proc.run(
                [
                    exe,
                    "show",
                    "--id",
                    pkg_id,
                    "--exact",
                    "--source",
                    self.source_arg,
                    "--accept-source-agreements",
                    "--disable-interactivity",
                ],
                timeout=60,
            )
            if rc == 0:
                data = self._parse_show(out)
                if data:
                    break
            if attempt == 0:
                time.sleep(0.8)
        else:
            return None
        if not data:
            return None
        name = ""
        m = re.search(r"^\s*Found\s+(.+?)\s*\[(.+?)\]", out, re.M)
        if m:
            name = m.group(1).strip()
        tags = tuple(t.strip() for t in (data.get("tags") or "").split(",") if t.strip())
        return Package(
            id=pkg_id,
            name=name or data.get("moniker") or pkg_id,
            source=self.key,
            version="" if data.get("version", "").lower() == "unknown" else data.get("version", ""),
            description=data.get("description", ""),
            publisher=data.get("publisher", ""),
            homepage=data.get("homepage", ""),
            license=data.get("license", ""),
            tags=tags,
            size=data.get("installer_url", "") and "" or "",
            extra={"installer_url": data.get("installer_url", "")},
        )

    def detail(self, pkg: Package) -> Package:
        found = self._show(pkg.id)
        if not found:
            return pkg
        return found.merged(
            name=pkg.name if pkg.name and pkg.name != pkg.id else found.name,
            description=found.description or pkg.description,
            category=found.category or pkg.category,
        )

    def _parse_show(self, text: str) -> dict:
        data: dict[str, str] = {}
        current = ""
        for raw in (text or "").splitlines():
            line = clean_line(raw)
            if not line.strip():
                current = ""
                continue
            m = re.match(r"^(\S[^:]{0,40}):\s*(.*)$", line)
            if m:
                key = _SHOW_ALIASES.get(m.group(1).strip().lower(), "")
                current = key
                if key:
                    data[key] = m.group(2).strip()
                continue
            if current and line.startswith((" ", "\t")):
                data[current] = (data.get(current, "") + " " + line.strip()).strip()
        return data

    # ---------- 已安装 / 更新 ----------
    def installed_version(self, pkg: Package) -> str:
        exe = self._exe()
        if not exe:
            return ""
        rc, out = proc.run(
            [exe, "list", "--id", pkg.id, "--exact", "--accept-source-agreements",
             "--disable-interactivity"],
            timeout=60,
        )
        if rc != 0:
            return ""
        for raw in out.splitlines():
            cols = split_cols(clean_line(raw))
            if len(cols) >= 3 and cols[1].lower() == pkg.id.lower():
                return cols[2]
        return ""

    def outdated(self) -> list[dict]:
        exe = self._exe()
        if not exe:
            return []
        rc, out = proc.run(
            [exe, "upgrade", "--include-unknown", "--accept-source-agreements",
             "--disable-interactivity"],
            timeout=180,
        )
        if rc not in (0, -1978335189, 0x8A15002B) and not out:
            return []
        rows: list[dict] = []
        started = False
        for raw in (out or "").splitlines():
            line = clean_line(raw)
            if not line.strip():
                continue
            low = line.lower()
            if not started:
                if "name" in low and "id" in low and ("version" in low or "版本" in line):
                    started = True
                continue
            if is_separator(line):
                continue
            cols = split_cols(line)
            if len(cols) < 4:
                continue
            source = cols[4].lower() if len(cols) >= 5 else self.source_arg
            if source != self.source_arg:
                continue
            rows.append(
                {
                    "name": cols[0].rstrip("…"),
                    "id": cols[1],
                    "source": self.key,
                    "current": cols[2],
                    "available": cols[3],
                }
            )
        return rows

    # ---------- 命令 ----------
    def install_cmd(self, pkg: Package) -> list[str]:
        exe = self._exe()
        if not exe:
            raise SourceError("未检测到 winget")
        return [
            exe,
            "install",
            "--id",
            pkg.id,
            "--exact",
            "--source",
            self.source_arg,
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--disable-interactivity",
        ]

    def upgrade_cmd(self, pkg: Package) -> list[str]:
        exe = self._exe()
        if not exe:
            raise SourceError("未检测到 winget")
        return [
            exe,
            "upgrade",
            "--id",
            pkg.id,
            "--exact",
            "--source",
            self.source_arg,
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--disable-interactivity",
        ]

    def uninstall_cmd(self, pkg: Package) -> list[str]:
        exe = self._exe()
        if not exe:
            raise SourceError("未检测到 winget")
        return [exe, "uninstall", "--id", pkg.id, "--exact", "--disable-interactivity"]


class MsStoreSource(WingetSource):
    key = "msstore"
    label = "Microsoft Store"
    accent = "#12B8FF"
    glyph = "M"
    source_arg = "msstore"
    description = "微软商店应用，通过 winget 的 msstore 源访问。"
    install_hint = "首次使用需接受商店源协议，程序已自动附带 --accept-source-agreements。"

    def _detect(self) -> tuple[str, str]:
        if not self._exe():
            return "missing", "未检测到 winget，商店源不可用"
        rc, out = proc.run(
            [self._exe(), "source", "list", "--disable-interactivity"], timeout=30
        )
        if rc == 0 and "msstore" not in (out or "").lower():
            return "missing", "winget 未配置 msstore 源，可执行 winget source reset --force"
        return "ready", "已就绪 · 商店源"

    def _show(self, pkg_id: str) -> Package | None:
        pkg = super()._show(pkg_id)
        if pkg is None:
            return None
        if not pkg.homepage:
            pkg.homepage = f"https://apps.microsoft.com/detail/{pkg_id}"
        return pkg