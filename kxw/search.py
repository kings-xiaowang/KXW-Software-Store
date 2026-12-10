"""多源并行搜索服务 + 内置软件目录。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal

from .async_utils import run_async
from .models import Package
from .sources.base import SourceBase
from .utils import alias_target

# 关键词整句检索召回不足时，拆词做并集检索（最多拆 3 个词）
_MAX_WORDS = 3


@dataclass
class SourceReport:
    key: str
    label: str
    ok: bool = False
    message: str = ""
    count: int = 0
    seconds: float = 0.0


@dataclass
class SearchPayload:
    query: str
    report: SourceReport
    packages: list[Package] = field(default_factory=list)


def split_words(query: str) -> list[str]:
    """把查询拆成可用于并集检索的词，过滤过短/纯符号片段。"""
    words = [w for w in re.split(r"[\s,;，；]+", query or "") if len(w) >= 2]
    seen: list[str] = []
    for word in words:
        if word.lower() not in {w.lower() for w in seen}:
            seen.append(word)
    return seen[:_MAX_WORDS]


def search_source(source: SourceBase, query: str, limit: int = 80) -> list[Package]:
    """单源检索：缩写别名 + 整句 + 词级扩展，合并去重。"""
    packages = list(source.search(query, limit) or [])
    seen = {p.key for p in packages}

    def merge(extra: list[Package]) -> None:
        for pkg in extra or []:
            if len(packages) >= limit:
                return
            if pkg.key in seen:
                continue
            seen.add(pkg.key)
            packages.append(pkg)

    # 缩写别名：vscode → Visual Studio Code，保证搜缩写也能命中本体
    target = alias_target(query)
    if target and len(packages) < max(10, limit // 6):
        try:
            merge(source.search(target, limit - len(packages)))
        except Exception:
            pass

    if len(packages) >= max(10, limit // 6):
        return packages[:limit]
    words = split_words(query)
    if len(words) < 2 and not target:
        return packages[:limit]

    for word in words:
        if len(packages) >= limit:
            break
        if word.lower() == (target or "").lower():
            continue
        try:
            merge(source.search(word, limit - len(packages)))
        except Exception:
            continue
    return packages[:limit]


class SearchService(QObject):
    """向多个软件源并行发起检索，逐个回传结果（流式展示）。"""

    source_result = Signal(object)  # SearchPayload
    finished = Signal(str, int, float, object)  # query, total, seconds, reports(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._token = 0

    def search(self, query: str, sources: list[SourceBase], limit: int = 80) -> int:
        self._token += 1
        token = self._token
        query = (query or "").strip()
        reports: list[SourceReport] = []
        started = time.time()
        if not sources:
            self.finished.emit(query, 0, 0.0, [])
            return token

        state = {"pending": len(sources), "total": 0}

        def deliver(report: SourceReport, packages: list[Package], state=state,
                    reports=reports, query=query, started=started, token=token):
            if token != self._token:
                return
            state["total"] += len(packages)
            reports.append(report)
            self.source_result.emit(SearchPayload(query, report, packages))
            state["pending"] -= 1
            if state["pending"] <= 0:
                self.finished.emit(query, state["total"], time.time() - started, reports)

        for source in sources:
            key, label = source.key, source.label

            def work(source=source) -> list[Package]:
                return search_source(source, query, limit)

            def ok(packages, key=key, label=label, deliver=deliver):
                deliver(
                    SourceReport(
                        key=key,
                        label=label,
                        ok=True,
                        message="正常",
                        count=len(packages or []),
                        seconds=0.0,
                    ),
                    list(packages or []),
                )

            def bad(message, key=key, label=label, deliver=deliver):
                deliver(
                    SourceReport(key=key, label=label, ok=False, message=str(message)),
                    [],
                )

            run_async(work, ok, bad)
        return token

    @staticmethod
    def refresh_one(source: SourceBase, query: str, limit: int = 80) -> list[Package]:
        return search_source(source, query, limit)


# ---------------------------------------------------------------- 内置目录
# (包 ID, 名称, 简介, 分类, 来源)  —— 均为可检索的真实包 ID，
# 点击卡片后由对应来源的 show/detail 拉取真实版本、发布者与官网。
_MSSTORE = "msstore"
_CATALOG: list[tuple[str, str, str, str, str]] = [
    # ---- 开发工具 ----
    ("Microsoft.VisualStudioCode", "Visual Studio Code", "轻量强大的代码编辑器，插件生态完善。", "开发工具", "winget"),
    ("Microsoft.VisualStudio.2022.Community", "Visual Studio 2022", "微软全家桶 IDE（社区版）。", "开发工具", "winget"),
    ("Git.Git", "Git", "分布式版本控制系统，开发必备。", "开发工具", "winget"),
    ("GitHub.GitHubDesktop", "GitHub Desktop", "Git 图形化客户端，提交与分支可视化。", "开发工具", "winget"),
    ("GitHub.cli", "GitHub CLI", "在命令行里管理 issue、PR 与仓库。", "开发工具", "winget"),
    ("SublimeHQ.SublimeText.4", "Sublime Text 4", "启动极快的编辑器，多光标好用。", "开发工具", "winget"),
    ("Neovim.Neovim", "Neovim", "现代化 Vim 分支，内置 LSP 生态。", "开发工具", "winget"),
    ("Vim.Vim", "Vim", "经典模态编辑器。", "开发工具", "winget"),
    ("Microsoft.PowerShell", "PowerShell 7", "跨平台现代命令行外壳。", "开发工具", "winget"),
    ("Microsoft.WindowsTerminal", "Windows Terminal", "现代化的多标签终端。", "开发工具", "winget"),
    ("JetBrains.Toolbox", "JetBrains Toolbox", "JetBrains 全家桶管理工具。", "开发工具", "winget"),
    ("JetBrains.IntelliJIDEA.Community", "IntelliJ IDEA CE", "Java/Kotlin 主力 IDE 社区版。", "开发工具", "winget"),
    ("JetBrains.PyCharm.Community", "PyCharm CE", "Python 开发 IDE 社区版。", "开发工具", "winget"),
    ("Docker.DockerDesktop", "Docker Desktop", "容器化开发环境。", "开发工具", "winget"),
    ("Postman.Postman", "Postman", "API 调试与协作平台。", "开发工具", "winget"),
    ("Insomnia.Insomnia", "Insomnia", "轻量 REST/GraphQL 调试客户端。", "开发工具", "winget"),
    ("dbeaver.dbeaver", "DBeaver", "通用数据库管理工具，支持主流数据库。", "开发工具", "winget"),
    ("HeidiSQL.HeidiSQL", "HeidiSQL", "轻量 MySQL/PostgreSQL 客户端。", "开发工具", "winget"),
    ("MongoDB.Compass.Community", "MongoDB Compass", "MongoDB 官方图形化管理工具。", "开发工具", "winget"),
    ("PuTTY.PuTTY", "PuTTY", "经典 SSH / Telnet 客户端。", "开发工具", "winget"),
    ("WinSCP.WinSCP", "WinSCP", "Windows 上的 SFTP/FTP 客户端。", "开发工具", "winget"),
    ("FileZilla.FileZilla", "FileZilla Client", "开源 FTP/SFTP 客户端。", "开发工具", "winget"),
    ("JanDeDobbeleer.OhMyPosh", "Oh My Posh", "终端提示符美化与信息增强。", "开发工具", "winget"),
    ("Notepad++.Notepad++", "Notepad++", "轻量文本编辑器，多语言高亮。", "开发工具", "winget"),
    ("Microsoft.WindowsSDK.10.0.22621", "Windows SDK", "Windows 原生开发所需头文件与工具。", "开发工具", "winget"),
    ("AndroidStudio.AndroidStudio", "Android Studio", "安卓官方 IDE。", "开发工具", "winget"),
    ("Unity.UnityHub", "Unity Hub", "Unity 引擎版本与项目管理器。", "开发工具", "winget"),
    ("GodotEngine.GodotEngine", "Godot Engine", "开源游戏引擎。", "开发工具", "winget"),
    ("Microsoft.VisualStudioCode.Insiders", "VS Code Insiders", "VS Code 每日构建版。", "开发工具", "winget"),

    # ---- 浏览器 ----
    ("Google.Chrome", "Google Chrome", "全球使用最广的浏览器。", "浏览器", "winget"),
    ("Mozilla.Firefox", "Mozilla Firefox", "注重隐私的开源浏览器。", "浏览器", "winget"),
    ("Microsoft.Edge", "Microsoft Edge", "Windows 内置 Chromium 浏览器。", "浏览器", "winget"),
    ("Brave.Brave", "Brave", "内置广告拦截的隐私浏览器。", "浏览器", "winget"),
    ("Vivaldi.Vivaldi", "Vivaldi", "高度可定制的浏览器。", "浏览器", "winget"),
    ("Opera.Opera", "Opera", "内置侧边栏与 VPN 的浏览器。", "浏览器", "winget"),
    ("Opera.OperaGX", "Opera GX", "面向玩家的游戏浏览器。", "浏览器", "winget"),
    ("TheBrowserCompany.Arc", "Arc", "重设计的现代化浏览器。", "浏览器", "winget"),
    ("TorProject.TorBrowser", "Tor Browser", "匿名网络浏览器。", "浏览器", "winget"),
    ("Google.Chrome.Beta", "Chrome Beta", "Chrome 测试通道。", "浏览器", "winget"),
    ("Mozilla.Firefox.ESR", "Firefox ESR", "企业长期支持版 Firefox。", "浏览器", "winget"),
    ("Waterfox.Waterfox", "Waterfox", "基于 Firefox 的 64 位浏览器。", "浏览器", "winget"),

    # ---- 办公效率 ----
    ("TheDocumentFoundation.LibreOffice", "LibreOffice", "开源办公套件，兼容 Office 格式。", "办公效率", "winget"),
    ("ONLYOFFICE.DesktopEditors", "ONLYOFFICE", "在线协作友好的办公套件。", "办公效率", "winget"),
    ("Kingsoft.WPSOffice", "WPS Office", "国产办公套件，轻量且兼容性好。", "办公效率", "winget"),
    ("Obsidian.Obsidian", "Obsidian", "本地优先的双链笔记。", "办公效率", "winget"),
    ("Notion.Notion", "Notion", "文档、数据库与协作一体化。", "办公效率", "winget"),
    ("Evernote.Evernote", "Evernote", "老牌跨平台笔记应用。", "办公效率", "winget"),
    ("Zoom.Zoom", "Zoom", "视频会议与网络研讨会。", "办公效率", "winget"),
    ("Slack.Slack", "Slack", "团队频道沟通与集成平台。", "办公效率", "winget"),
    ("Microsoft.Teams", "Microsoft Teams", "微软团队协作与会议客户端。", "办公效率", "winget"),
    ("Adobe.Acrobat.Reader.64-bit", "Acrobat Reader", "PDF 阅读与批注标准工具。", "办公效率", "winget"),
    ("SumatraPDF.SumatraPDF", "SumatraPDF", "极轻量的 PDF/电子书阅读器。", "办公效率", "winget"),
    ("Calibre.Calibre", "Calibre", "电子书管理与格式转换。", "办公效率", "winget"),
    ("AnyDesk.AnyDesk", "AnyDesk", "低延迟远程桌面。", "办公效率", "winget"),
    ("ToDesk.ToDesk", "ToDesk", "国产远程控制工具，跨设备流畅。", "办公效率", "winget"),
    ("Microsoft.Office", "Microsoft 365", "Office 全家桶订阅版。", "办公效率", "winget"),
    ("Zotero.Zotero", "Zotero", "文献管理与引用工具。", "办公效率", "winget"),
    ("Typora.Typora", "Typora", "所见即所得的 Markdown 编辑器。", "办公效率", "winget"),

    # ---- 系统工具 ----
    ("7zip.7zip", "7-Zip", "高压缩比的开源压缩工具。", "系统工具", "winget"),
    ("voidtools.Everything", "Everything", "毫秒级本地文件搜索。", "系统工具", "winget"),
    ("Microsoft.PowerToys", "PowerToys", "微软官方系统增强工具集。", "系统工具", "winget"),
    ("Rufus.Rufus", "Rufus", "U 盘启动盘制作工具。", "系统工具", "winget"),
    ("Balena.Etcher", "balenaEtcher", "跨平台镜像写入工具。", "系统工具", "winget"),
    ("Ventoy.Ventoy", "Ventoy", "多镜像启动 U 盘方案。", "系统工具", "winget"),
    ("CrystalDewWorld.CrystalDiskInfo", "CrystalDiskInfo", "硬盘健康状态监测。", "系统工具", "winget"),
    ("CrystalDewWorld.CrystalDiskMark", "CrystalDiskMark", "硬盘读写性能测试。", "系统工具", "winget"),
    ("Piriform.CCleaner", "CCleaner", "系统垃圾清理与优化。", "系统工具", "winget"),
    ("AntibodySoftware.WizTree", "WizTree", "极快的磁盘空间分析。", "系统工具", "winget"),
    ("CPUID.CPU-Z", "CPU-Z", "CPU 与主板信息检测。", "系统工具", "winget"),
    ("TechPowerUp.GPU-Z", "GPU-Z", "显卡参数与温度监控。", "系统工具", "winget"),
    ("REALiX.HWiNFO", "HWiNFO", "全面的硬件传感器监控。", "系统工具", "winget"),
    ("Microsoft.Sysinternals.Autoruns", "Autoruns", "开机自启项深度排查。", "系统工具", "winget"),
    ("Microsoft.Sysinternals.ProcessExplorer", "Process Explorer", "比任务管理器更强的进程查看器。", "系统工具", "winget"),
    ("qBittorrent.qBittorrent", "qBittorrent", "开源 BT 下载客户端。", "系统工具", "winget"),
    ("Transmission.Transmission", "Transmission", "轻量 BT 客户端。", "系统工具", "winget"),
    ("WinMerge.WinMerge", "WinMerge", "文件与目录差异对比。", "系统工具", "winget"),
    ("RustDesk.RustDesk", "RustDesk", "开源自建远程桌面。", "系统工具", "winget"),
    ("LocalSend.LocalSend", "LocalSend", "局域网点对点文件传输。", "系统工具", "winget"),
    ("QL-Win.QuickLook", "QuickLook", "空格键快速预览文件。", "系统工具", "winget"),
    ("Nilesoft.Shell", "Nilesoft Shell", "现代化 Windows 右键菜单。", "系统工具", "winget"),
    ("FilesCommunity.Files", "Files", "现代化的文件管理器。", "系统工具", "winget"),
    ("Microsoft.PowerToys.Preview", "PowerToys (Preview)", "PowerToys 预览版。", "系统工具", "winget"),

    # ---- 媒体影音 ----
    ("VideoLAN.VLC", "VLC media player", "几乎支持所有格式的播放器。", "媒体影音", "winget"),
    ("OBSProject.OBSStudio", "OBS Studio", "开源直播与录屏软件。", "媒体影音", "winget"),
    ("Spotify.Spotify", "Spotify", "主流在线音乐流媒体客户端。", "媒体影音", "winget"),
    ("Apple.iTunes", "iTunes", "Apple 设备管理与媒体库。", "媒体影音", "winget"),
    ("Audacity.Audacity", "Audacity", "开源音频录制与编辑。", "媒体影音", "winget"),
    ("HandBrake.HandBrake", "HandBrake", "开源视频转码工具。", "媒体影音", "winget"),
    ("Gyan.FFmpeg", "FFmpeg", "音视频处理瑞士军刀。", "媒体影音", "winget"),
    ("KDE.Kdenlive", "Kdenlive", "开源非线性视频剪辑。", "媒体影音", "winget"),
    ("BlackmagicDesign.DaVinciResolve", "DaVinci Resolve", "专业调色与剪辑（免费版）。", "媒体影音", "winget"),
    ("foobar2000.foobar2000", "foobar2000", "极简高音质音乐播放器。", "媒体影音", "winget"),
    ("AIMP.AIMP", "AIMP", "轻量多功能音乐播放器。", "媒体影音", "winget"),
    ("NetEase.CloudMusic", "网易云音乐", "国内主流音乐平台客户端。", "媒体影音", "winget"),
    ("Tencent.QQMusic", "QQ 音乐", "腾讯音乐客户端。", "媒体影音", "winget"),
    ("Bilibili.Bilibili", "哔哩哔哩", "B 站桌面客户端。", "媒体影音", "winget"),
    ("mpv.net.mpv.net", "mpv.net", "基于 mpv 的强力播放器。", "媒体影音", "winget"),

    # ---- 通讯社交 ----
    ("Discord.Discord", "Discord", "语音、社群与频道沟通工具。", "通讯社交", "winget"),
    ("Telegram.TelegramDesktop", "Telegram Desktop", "跨平台即时通讯客户端。", "通讯社交", "winget"),
    ("Tencent.WeChat", "微信", "国内主流即时通讯与支付。", "通讯社交", "winget"),
    ("Tencent.WeCom", "企业微信", "企业协作与客户联系。", "通讯社交", "winget"),
    ("Tencent.QQ.NT", "QQ", "腾讯 QQ 新版客户端。", "通讯社交", "winget"),
    ("ByteDance.Feishu", "飞书", "字节跳动的一站式协作平台。", "通讯社交", "winget"),
    ("Alibaba.DingTalk", "钉钉", "阿里企业协同办公。", "通讯社交", "winget"),
    ("Mozilla.Thunderbird", "Thunderbird", "开源邮件与日历客户端。", "通讯社交", "winget"),
    ("Signal.Signal", "Signal", "端到端加密即时通讯。", "通讯社交", "winget"),
    ("Element.Element", "Element", "基于 Matrix 的去中心化聊天。", "通讯社交", "winget"),
    ("Zoom.Zoom.Workplace", "Zoom Workplace", "Zoom 新版工作台客户端。", "通讯社交", "winget"),
    ("Microsoft.Teams.Classic", "Teams Classic", "Teams 经典客户端。", "通讯社交", "winget"),

    # ---- 设计创作 ----
    ("BlenderFoundation.Blender", "Blender", "开源三维建模与渲染套件。", "设计创作", "winget"),
    ("GIMP.GIMP", "GIMP", "开源图像处理软件。", "设计创作", "winget"),
    ("Inkscape.Inkscape", "Inkscape", "专业矢量绘图工具。", "设计创作", "winget"),
    ("Krita.Krita", "Krita", "面向插画与概念设计的绘画软件。", "设计创作", "winget"),
    ("dotPDN.PaintDotNet", "Paint.NET", "轻量位图编辑，入门友好。", "设计创作", "winget"),
    ("Figma.Figma", "Figma", "在线协作 UI 设计工具。", "设计创作", "winget"),
    ("Canva.Canva", "Canva", "模板化平面设计平台。", "设计创作", "winget"),
    ("Adobe.CreativeCloud", "Adobe Creative Cloud", "Adobe 全家桶管理端。", "设计创作", "winget"),
    ("FreeCAD.FreeCAD", "FreeCAD", "开源参数化三维 CAD。", "设计创作", "winget"),
    ("OpenSCAD.OpenSCAD", "OpenSCAD", "脚本化实体建模，3D 打印常用。", "设计创作", "winget"),
    ("Ultimaker.Cura", "Ultimaker Cura", "主流 3D 打印切片软件。", "设计创作", "winget"),
    ("Prusa3D.PrusaSlicer", "PrusaSlicer", "Prusa 官方切片器。", "设计创作", "winget"),
    ("Bambulab.Bambustudio", "Bambu Studio", "拓竹打印机切片与管理。", "设计创作", "winget"),
    ("Autodesk.Fusion360", "Fusion 360", "云端三维 CAD/CAM。", "设计创作", "winget"),

    # ---- 安全防护 ----
    ("Bitwarden.Bitwarden", "Bitwarden", "开源密码管理器。", "安全防护", "winget"),
    ("KeePassXCTeam.KeePassXC", "KeePassXC", "离线开源密码库。", "安全防护", "winget"),
    ("Malwarebytes.Malwarebytes", "Malwarebytes", "反恶意软件扫描。", "安全防护", "winget"),
    ("Proton.ProtonVPN", "Proton VPN", "注重隐私的 VPN 客户端。", "安全防护", "winget"),
    ("OpenVPNTechnologies.OpenVPN", "OpenVPN", "开源 VPN 客户端。", "安全防护", "winget"),
    ("WireGuard.WireGuard", "WireGuard", "现代轻量 VPN 隧道。", "安全防护", "winget"),
    ("VeraCrypt.VeraCrypt", "VeraCrypt", "磁盘加密工具。", "安全防护", "winget"),
    ("Cryptomator.Cryptomator", "Cryptomator", "云盘文件透明加密。", "安全防护", "winget"),
    ("sandboxie-plus.Sandboxie", "Sandboxie Plus", "沙盒隔离运行程序。", "安全防护", "winget"),
    ("BleachBit.BleachBit", "BleachBit", "开源隐私清理工具。", "安全防护", "winget"),
    ("GenDigital.NortonSecurity", "Norton Security", "诺顿安全套件。", "安全防护", "winget"),
    ("Avast.Avast.FreeAntivirus", "Avast Free Antivirus", "免费杀毒软件。", "安全防护", "winget"),

    # ---- 游戏娱乐 ----
    ("Valve.Steam", "Steam", "最大的 PC 游戏发行平台。", "游戏娱乐", "winget"),
    ("EpicGames.EpicGamesLauncher", "Epic Games Launcher", "Epic 游戏商店与引擎入口。", "游戏娱乐", "winget"),
    ("GOG.Galaxy", "GOG Galaxy", "GOG 游戏客户端。", "游戏娱乐", "winget"),
    ("ElectronicArts.EADesktop", "EA app", "EA 游戏平台。", "游戏娱乐", "winget"),
    ("Ubisoft.Connect", "Ubisoft Connect", "育碧游戏平台。", "游戏娱乐", "winget"),
    ("Blizzard.BattleNet", "Battle.net", "暴雪游戏平台。", "游戏娱乐", "winget"),
    ("Playnite.Playnite", "Playnite", "多平台游戏库统一管理。", "游戏娱乐", "winget"),
    ("RetroArch.RetroArch", "RetroArch", "多机种模拟器前端。", "游戏娱乐", "winget"),
    ("DolphinEmulator.Dolphin", "Dolphin", "GameCube/Wii 模拟器。", "游戏娱乐", "winget"),
    ("Parsec.Parsec", "Parsec", "低延迟游戏串流。", "游戏娱乐", "winget"),
    ("itch.io.Itch", "itch.io", "独立游戏平台客户端。", "游戏娱乐", "winget"),
    ("RockstarGames.Launcher", "Rockstar Games Launcher", "R 星游戏平台。", "游戏娱乐", "winget"),

    # ---- 运行环境 ----
    ("Python.Python.3.12", "Python 3.12", "主流脚本与数据科学语言运行时。", "运行环境", "winget"),
    ("Python.Python.3.13", "Python 3.13", "最新稳定版 Python。", "运行环境", "winget"),
    ("OpenJS.NodeJS.LTS", "Node.js LTS", "JavaScript 运行时（长期支持）。", "运行环境", "winget"),
    ("OpenJS.NodeJS", "Node.js", "JavaScript 运行时（当前版）。", "运行环境", "winget"),
    ("EclipseAdoptium.Temurin.21.JDK", "Temurin JDK 21", "开源 Java 21 运行环境。", "运行环境", "winget"),
    ("Microsoft.DotNet.SDK.8", ".NET SDK 8", ".NET 8 开发工具链。", "运行环境", "winget"),
    ("GoLang.Go", "Go", "Go 语言工具链。", "运行环境", "winget"),
    ("Rustlang.Rustup", "Rustup", "Rust 工具链安装器。", "运行环境", "winget"),
    ("DenoLand.Deno", "Deno", "安全的 JS/TS 运行时。", "运行环境", "winget"),
    ("Oven-sh.Bun", "Bun", "极快的 JS 运行时与包管理。", "运行环境", "winget"),
    ("pnpm.pnpm", "pnpm", "节省磁盘的 Node 包管理器。", "运行环境", "winget"),
    ("Yarn.Yarn", "Yarn", "快速可靠的包管理器。", "运行环境", "winget"),
    ("Anaconda.Anaconda3", "Anaconda3", "数据科学发行版。", "运行环境", "winget"),
    ("Microsoft.VCRedist.2015+.x64", "VC++ 运行库", "微软 C++ 运行库（x64）。", "运行环境", "winget"),
    ("Nvidia.CUDA", "CUDA Toolkit", "NVIDIA GPU 计算工具链。", "运行环境", "winget"),
    ("GitHub.GitLFS", "Git LFS", "Git 大文件扩展。", "运行环境", "winget"),

    # ---- 其他 ----
    ("Google.Drive", "Google Drive", "云端文件同步。", "其他", "winget"),
    ("Dropbox.Dropbox", "Dropbox", "跨平台文件同步。", "其他", "winget"),
    ("Microsoft.OneDrive", "OneDrive", "微软云盘客户端。", "其他", "winget"),
    ("Nextcloud.NextcloudDesktop", "Nextcloud", "自建云盘同步客户端。", "其他", "winget"),
    ("Syncthing.Syncthing", "Syncthing", "点对点文件同步。", "其他", "winget"),
    ("Tailscale.Tailscale", "Tailscale", "基于 WireGuard 的组网工具。", "其他", "winget"),
    ("ZeroTier.ZeroTier.One", "ZeroTier One", "虚拟局域网组网。", "其他", "winget"),
    ("TeamViewer.TeamViewer", "TeamViewer", "远程支持与协作。", "其他", "winget"),
    ("Microsoft.PowerBI", "Power BI Desktop", "数据可视化与报表。", "其他", "winget"),
    ("RARLab.WinRAR", "WinRAR", "老牌压缩工具。", "其他", "winget"),
    ("WhatsApp.WhatsApp", "WhatsApp", "桌面版 WhatsApp 客户端。", "其他", _MSSTORE),
]


def _clean_catalog() -> list[tuple[str, str, str, str, str]]:
    rows = []
    for pid, name, desc, cat, src in _CATALOG:
        if not pid or name == "—" or "?" in pid:
            continue
        rows.append((pid.strip(), name, desc, cat, src))
    return rows


def featured_packages() -> list[Package]:
    """内置软件目录（真实包 ID，点击后拉取真实详情与版本）。"""
    packages: list[Package] = []
    seen: set[str] = set()
    for pid, name, desc, cat, src in _clean_catalog():
        key = f"{src}:{pid}"
        if key in seen:
            continue
        seen.add(key)
        packages.append(
            Package(id=pid, name=name, source=src, description=desc, category=cat)
        )
    return packages
