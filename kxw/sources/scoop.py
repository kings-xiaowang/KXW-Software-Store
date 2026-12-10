"""Scoop 软件源（基于本地 scoop 安装与 buckets 清单）。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .. import proc
from ..models import Package
from ..utils import clean_line, is_separator, split_cols
from .base import SourceBase, SourceError


def scoop_root() -> Path | None:
    env = os.environ.get("SCOOP")
    candidates = [Path(env)] if env else []
    candidates.append(Path.home() / "scoop")
    for path in candidates:
        if path.is_dir():
            return path
    return None


def _find_scoop() -> str:
    root = scoop_root()
    extras = []
    if root:
        extras = [str(root / "shims" / "scoop.cmd"), str(root / "shims" / "scoop.ps1")]
    return proc.resolve_exe("scoop", extras)


class ScoopSource(SourceBase):
    key = "scoop"
    label = "Scoop"
    accent = "#22C55E"
    glyph = "S"
    description = "面向开发者的免安装包管理器，绿色便携、易于清理。"
    install_hint = (
        "安装命令（普通 PowerShell）：\n"
        'Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force; '
        'irm get.scoop.sh | iex'
    )

    def __init__(self, settings=None):
        super().__init__(settings)
        self._list_cache: dict[str, str] | None = None

    # ---------- 状态 ----------
    def _detect(self) -> tuple[str, str]:
        exe = _find_scoop()
        root = scoop_root()
        if not exe or not root:
            return "missing", "未安装 Scoop"
        rc, out = proc.run(proc.command_argv(exe, ["--version"]), timeout=45)
        if rc != 0 and not out:
            return "degraded", "scoop 命令无法执行"
        version = ""
        for line in (out or "").splitlines():
            line = clean_line(line).strip()
            if line.lower().startswith("current scoop version"):
                version = line.split(":", 1)[-1].strip()
                break
        return "ready", f"已就绪 · {version or 'scoop'}"

    # ---------- 搜索 ----------
    def search(self, query: str, limit: int = 30) -> list[Package]:
        query = (query or "").strip()
        if not query:
            return []
        exe = _find_scoop()
        if not exe:
            raise SourceError("未安装 Scoop，无法搜索")
        rc, out = proc.run(proc.command_argv(exe, ["search", query]), timeout=120)
        if rc != 0 and not out:
            raise SourceError("scoop search 执行失败")
        packages: list[Package] = []
        started = False
        for raw in (out or "").splitlines():
            line = clean_line(raw)
            if not line.strip():
                continue
            low = line.lower()
            if not started:
                if "name" in low and "version" in low:
                    started = True
                continue
            if is_separator(line):
                continue
            cols = split_cols(line)
            if len(cols) < 2:
                continue
            name, version = cols[0], cols[1]
            bucket = cols[2] if len(cols) > 2 else ""
            packages.append(
                Package(
                    id=name,
                    name=name,
                    source=self.key,
                    version=version,
                    extra={"bucket": bucket},
                )
            )
            if len(packages) >= limit:
                break
        if not packages and "no matches" in (out or "").lower():
            return []
        return packages

    # ---------- 详情 ----------
    def _manifest(self, name: str) -> dict:
        root = scoop_root()
        if not root:
            return {}
        for manifest in (root / "buckets").glob(f"*/bucket/{name}.json"):
            try:
                return json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:
                continue
        return {}

    def detail(self, pkg: Package) -> Package:
        data = self._manifest(pkg.id)
        if not data:
            return pkg
        license_field = data.get("license")
        if isinstance(license_field, dict):
            license_text = license_field.get("identifier") or license_field.get("name") or ""
        else:
            license_text = str(license_field or "")
        description = data.get("description") or ""
        if isinstance(description, list):
            description = " ".join(str(d) for d in description)
        return pkg.merged(
            name=data.get("name") if isinstance(data.get("name"), str) else pkg.name,
            version=str(data.get("version") or pkg.version),
            description=str(description),
            homepage=str(data.get("homepage") or ""),
            license=license_text,
            tags=tuple(data.get("tags") or ()),
        )

    # ---------- 已安装 / 更新 ----------
    def _installed_map(self, refresh: bool = False) -> dict[str, str]:
        if self._list_cache is not None and not refresh:
            return self._list_cache
        exe = _find_scoop()
        result: dict[str, str] = {}
        if exe:
            rc, out = proc.run(proc.command_argv(exe, ["list"]), timeout=90)
            started = False
            for raw in (out or "").splitlines():
                line = clean_line(raw)
                if not line.strip():
                    continue
                low = line.lower()
                if not started:
                    if "name" in low and "version" in low:
                        started = True
                    continue
                if is_separator(line):
                    continue
                cols = split_cols(line)
                if len(cols) >= 2 and " " not in cols[0]:
                    result[cols[0].lower()] = cols[1]
        self._list_cache = result
        return result

    def installed_version(self, pkg: Package) -> str:
        return self._installed_map().get(pkg.id.lower(), "")

    def outdated(self) -> list[dict]:
        exe = _find_scoop()
        if not exe:
            return []
        rc, out = proc.run(proc.command_argv(exe, ["status"]), timeout=180)
        if rc != 0 and not out:
            return []
        rows: list[dict] = []
        started = False
        for raw in (out or "").splitlines():
            line = clean_line(raw)
            if not line.strip():
                continue
            low = line.lower()
            if not started:
                if "name" in low and "latest" in low:
                    started = True
                continue
            if is_separator(line):
                continue
            cols = split_cols(line)
            if len(cols) < 3:
                continue
            rows.append(
                {
                    "name": cols[0],
                    "id": cols[0],
                    "source": self.key,
                    "current": cols[1],
                    "available": cols[2],
                }
            )
        return rows

    # ---------- 命令 ----------
    def _argv(self, args: list[str]) -> list[str]:
        exe = _find_scoop()
        if not exe:
            raise SourceError("未安装 Scoop")
        return proc.command_argv(exe, args)

    def install_cmd(self, pkg: Package) -> list[str]:
        return self._argv(["install", pkg.id])

    def upgrade_cmd(self, pkg: Package) -> list[str]:
        return self._argv(["update", pkg.id])

    def uninstall_cmd(self, pkg: Package) -> list[str]:
        return self._argv(["uninstall", pkg.id])