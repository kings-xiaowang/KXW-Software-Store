"""Chocolatey 软件源。

搜索/详情走官方 OData 社区源（无需本地安装 choco 即可浏览），
安装/升级/卸载走本地 choco CLI。
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .. import proc
from ..models import Package
from ..utils import looks_like_package_id, short_text, strip_html
from .base import SourceBase, SourceError

API_ROOT = "https://community.chocolatey.org/api/v2"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
    "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
}
HEADERS = {
    "User-Agent": "Chocolatey/2.4.0 (KXW Software Store)",
    "Accept": "application/atom+xml, application/xml, text/xml",
}


def _find_choco() -> str:
    return proc.resolve_exe(
        "choco",
        [
            r"C:\ProgramData\chocolatey\bin\choco.exe",
            r"C:\ProgramData\chocolatey\choco.exe",
        ],
    )


def _http_get(url: str, timeout: float = 20.0) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class ChocoSource(SourceBase):
    key = "choco"
    label = "Chocolatey"
    accent = "#8B5CF6"
    glyph = "C"
    description = "社区驱动的 Windows 包管理器，软件库庞大、安装脚本成熟。"
    install_hint = (
        "安装命令（管理员 PowerShell）：\n"
        'Set-ExecutionPolicy Bypass -Scope Process -Force; '
        'iwr https://community.chocolatey.org/install.ps1 -UseBasicParsing | iex'
    )

    # ---------- 状态 ----------
    def _detect(self) -> tuple[str, str]:
        exe = _find_choco()
        if not exe:
            return "degraded", "未安装 choco CLI：可浏览与搜索，安装前需先安装 Chocolatey"
        rc, out = proc.run([exe, "--version"], timeout=30)
        version = ""
        for line in (out or "").splitlines():
            if re.match(r"^\d+\.\d+", line.strip()):
                version = line.strip()
                break
        if rc != 0:
            return "degraded", short_text(out or "choco 执行异常", 120)
        return "ready", f"已就绪 · {version or 'choco'}"

    # ---------- 搜索 ----------
    def search(self, query: str, limit: int = 30) -> list[Package]:
        query = (query or "").strip()
        if not query:
            return []
        if looks_like_package_id(query) and "." not in query:
            exact = self._fetch_one(query)
            if exact:
                return [exact]
        try:
            return self._search_http(query, limit)
        except Exception as exc:  # 网络失败时退回本地 CLI
            local = self._search_cli(query, limit)
            if local:
                return local
            raise SourceError(f"Chocolatey 社区源访问失败：{exc}") from exc

    def _search_http(self, query: str, limit: int) -> list[Package]:
        term = query.replace("'", "''")
        url = (
            f"{API_ROOT}/Search()?searchTerm='{urllib.parse.quote(term)}'"
            f"&targetFramework=''&includePrerelease=false&$skip=0&$top={limit}"
            f"&$filter=IsLatestVersion"
        )
        root = ET.fromstring(_http_get(url))
        packages: list[Package] = []
        for entry in root.findall("a:entry", NS):
            pkg = self._entry_to_package(entry)
            if pkg:
                packages.append(pkg)
        return packages

    def _entry_to_package(self, entry) -> Package | None:
        props = entry.find("m:properties", NS)
        if props is None:
            props = entry.find("a:content/m:properties", NS)
        title = (entry.findtext("a:title", default="", namespaces=NS) or "").strip()
        summary = (entry.findtext("a:summary", default="", namespaces=NS) or "").strip()
        if props is None:
            return None

        def val(tag: str) -> str:
            return (props.findtext(f"d:{tag}", default="", namespaces=NS) or "").strip()

        pkg_id = val("Id") or title
        if not pkg_id:
            return None
        tags = tuple(t.strip() for t in val("Tags").split() if t.strip())
        return Package(
            id=pkg_id,
            name=val("Title") or summary or title or pkg_id,
            source=self.key,
            version=val("Version"),
            description=short_text(strip_html(val("Description")), 900),
            publisher=val("Authors"),
            homepage=val("ProjectUrl"),
            license=val("LicenseUrl"),
            icon_url=val("IconUrl"),
            tags=tags,
            size=val("PackageSize"),
            extra={"downloads": val("DownloadCount")},
        )

    def _fetch_one(self, pkg_id: str) -> Package | None:
        try:
            url = f"{API_ROOT}/Packages(Id='{urllib.parse.quote(pkg_id)}',Version='latest')"
            root = ET.fromstring(_http_get(url))
            return self._entry_to_package(root)
        except Exception:
            return None

    def _search_cli(self, query: str, limit: int) -> list[Package]:
        exe = _find_choco()
        if not exe:
            return []
        rc, out = proc.run(
            [exe, "search", query, "--limit-output", "--no-progress", "--exact"],
            timeout=90,
        )
        if rc != 0:
            rc, out = proc.run(
                [exe, "search", query, "--limit-output", "--no-progress"], timeout=90
            )
        packages = []
        for line in (out or "").splitlines():
            if "|" not in line:
                continue
            parts = line.split("|")
            if len(parts) < 2:
                continue
            packages.append(
                Package(id=parts[0].strip(), name=parts[0].strip(), source=self.key,
                        version=parts[1].strip())
            )
            if len(packages) >= limit:
                break
        return packages

    # ---------- 详情 ----------
    def detail(self, pkg: Package) -> Package:
        found = self._fetch_one(pkg.id)
        if not found:
            return pkg
        return pkg.merged(
            description=found.description or pkg.description,
            publisher=found.publisher or pkg.publisher,
            homepage=found.homepage or pkg.homepage,
            license=found.license or pkg.license,
            icon_url=found.icon_url or pkg.icon_url,
            tags=found.tags or pkg.tags,
            version=pkg.version or found.version,
        )

    def installed_version(self, pkg: Package) -> str:
        exe = _find_choco()
        if not exe:
            return ""
        rc, out = proc.run([exe, "list", "--limit-output", "--no-progress", pkg.id], timeout=60)
        if rc != 0:
            return ""
        for line in out.splitlines():
            parts = line.split("|")
            if len(parts) >= 2 and parts[0].strip().lower() == pkg.id.lower():
                return parts[1].strip()
        return ""

    # ---------- 更新 ----------
    def outdated(self) -> list[dict]:
        exe = _find_choco()
        if not exe:
            return []
        rc, out = proc.run(
            [exe, "outdated", "--limit-output", "--no-progress", "--ignore-pinned"], timeout=180
        )
        rows: list[dict] = []
        for line in (out or "").splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 3 or parts[0].lower().startswith("chocolatey"):
                continue
            if parts[3:4] and parts[3].lower() == "true":
                continue
            rows.append(
                {
                    "name": parts[0],
                    "id": parts[0],
                    "source": self.key,
                    "current": parts[1],
                    "available": parts[2],
                }
            )
        return rows

    # ---------- 命令 ----------
    def _require_cli(self) -> str:
        exe = _find_choco()
        if not exe:
            raise SourceError(
                "未安装 Chocolatey CLI，请先在管理员 PowerShell 中执行安装命令后再安装该软件"
            )
        return exe

    def install_cmd(self, pkg: Package) -> list[str]:
        return [self._require_cli(), "install", pkg.id, "-y", "--no-progress", "--limit-output"]

    def upgrade_cmd(self, pkg: Package) -> list[str]:
        return [self._require_cli(), "upgrade", pkg.id, "-y", "--no-progress", "--limit-output"]

    def uninstall_cmd(self, pkg: Package) -> list[str]:
        return [self._require_cli(), "uninstall", pkg.id, "-y", "--no-progress"]