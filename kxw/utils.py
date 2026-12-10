"""纯工具函数：输出清洗、单位换算、分类推断、表格解析。"""

from __future__ import annotations

import re

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")
_BLOCK_RE = re.compile(r"[\u2588\u2593\u2592\u2591\u25a0\u25a1\u2501\u2500]+")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_DASH_LINE_RE = re.compile(r"^[\s\-\u2014\u2500\u2501]+$")


def clean_line(line: str) -> str:
    """去掉 ANSI 控制符、进度条方块和残留控制字符。"""
    line = _ANSI_RE.sub("", line)
    line = _CTRL_RE.sub("", line)
    line = _BLOCK_RE.sub("", line)
    return line.rstrip()


def is_separator(line: str) -> bool:
    return bool(line.strip()) and bool(_DASH_LINE_RE.match(line))


def split_cols(line: str) -> list[str]:
    """按 2 个以上空格切分 CLI 表格行（winget / scoop 的列分隔方式）。"""
    return [c.strip() for c in re.split(r"\s{2,}", line.strip()) if c.strip()]


def human_bytes(num: float) -> str:
    if not num or num <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    value = float(num)
    while value >= 1024 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    return f"{value:.1f} {units[idx]}"


def human_speed(bps: float) -> str:
    if not bps or bps <= 0:
        return ""
    return human_bytes(bps) + "/s"


def short_text(text: str, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


# 常见缩写 → 正式名称。winget 按 name/id/moniker/tag 匹配，
# 搜 "vscode" 命中不到 "Microsoft.VisualStudioCode"（ID 里是 visualstudio），
# 因此这里补一层别名扩展，让缩写也能搜到本体。
_ALIASES = {
    "vscode": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "code": "Visual Studio Code",
    "vs": "Visual Studio",
    "7z": "7-Zip",
    "7zip": "7-Zip",
    "winrar": "WinRAR",
    "node": "Node.js",
    "nodejs": "Node.js",
    "idea": "IntelliJ IDEA",
    "pycharm": "PyCharm",
    "webstorm": "WebStorm",
    "goland": "GoLand",
    "clion": "CLion",
    "wechat": "WeChat",
    "微信": "WeChat",
    "wps": "WPS Office",
    "office": "Microsoft Office",
    "everything": "Everything",
    "notepad": "Notepad++",
    "terminal": "Windows Terminal",
    "powershell": "PowerShell",
    "obs": "OBS Studio",
    "obs studio": "OBS Studio",
    "gimp": "GIMP",
    "blender": "Blender",
    "teams": "Microsoft Teams",
    "edge": "Microsoft Edge",
    "chrome": "Google Chrome",
    "firefox": "Mozilla Firefox",
    "steam": "Steam",
    "discord": "Discord",
    "telegram": "Telegram Desktop",
    "whatsapp": "WhatsApp",
    "vlc": "VLC media player",
    "potplayer": "PotPlayer",
    "钉钉": "DingTalk",
    "飞书": "Feishu",
    "迅雷": "Thunder",
    "网易云": "NetEase CloudMusic",
    "qq音乐": "QQMusic",
    "b站": "Bilibili",
    "哔哩哔哩": "Bilibili",
    "7-zip": "7-Zip",
    "vmware": "VMware Workstation",
    "virtualbox": "Oracle VM VirtualBox",
    "xshell": "NetSarang Xshell",
    "xftp": "NetSarang Xftp",
    "navicat": "Navicat Premium",
    "sublime": "Sublime Text",
    "androidstudio": "Android Studio",
    "android studio": "Android Studio",
    "unity": "Unity Hub",
    "godot": "Godot Engine",
}


def alias_target(query: str) -> str:
    """把缩写映射到正式名称；没有别名时返回空串。"""
    key = re.sub(r"\s+", " ", (query or "").strip().lower())
    target = _ALIASES.get(key, "")
    if target and target.lower() != key:
        return target
    return ""


def strip_html(text: str) -> str:
    import html as _html

    text = re.sub(r"<\s*(br|/p|/div)[^>]*>", " ", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = _html.unescape(text)
    return re.sub(r"\s{2,}", " ", text).strip()


_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("开发工具", ("code", "ide", "developer", "git", "python", "node", "java", "golang",
                "rust", "docker", "kubernetes", "terminal", "shell", "database", "sql",
                "api", "compiler", "开发", "编程", "编辑器", "调试", "终端")),
    ("浏览器", ("browser", "chrome", "firefox", "edge", "opera", "brave", "vivaldi",
              "浏览器")),
    ("办公效率", ("office", "word", "excel", "powerpoint", "pdf", "note", "todo",
               "notion", "obsidian", "office", "办公", "笔记", "文档", "表格", "邮件")),
    ("系统工具", ("system", "utility", "driver", "cleaner", "uninstall", "partition",
               "backup", "压缩", "解压", "系统", "驱动", "优化", "清理", "装机",
               "7zip", "winrar", "everything", "powertoys", "磁盘")),
    ("媒体影音", ("media", "video", "audio", "player", "music", "codec", "ffmpeg",
               "obs", "vlc", "spotify", "影音", "播放", "音乐", "视频", "剪辑", "录屏")),
    ("通讯社交", ("chat", "messenger", "discord", "telegram", "slack", "zoom", "wechat",
               "qq", "通讯", "聊天", "会议", "社交")),
    ("设计创作", ("design", "photo", "image", "graphic", "blender", "inkscape", "gimp",
               "figma", "adobe", "设计", "图像", "绘图", "修图", "建模", "3d")),
    ("安全防护", ("security", "antivirus", "vpn", "firewall", "password", "encrypt",
               "安全", "杀毒", "加密", "密码", "防火墙")),
    ("游戏娱乐", ("game", "steam", "emulator", "gaming", "游戏", "模拟器", "娱乐")),
    ("运行环境", ("runtime", "redistributable", "framework", "sdk", "jdk", "dotnet",
               "visual c++", "运行库", "运行时")),
]


def classify(name: str = "", description: str = "", tags=()) -> str:
    text = " ".join([name or "", description or "", " ".join(tags or ())]).lower()
    for category, words in _CATEGORY_RULES:
        for word in words:
            if word in text:
                return category
    return "其他"


def looks_like_package_id(text: str) -> bool:
    """判断输入是否更像包 ID 而不是自然语言关键词。"""
    text = (text or "").strip()
    if not text or " " in text:
        return False
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]{3,}", text):
        return "." in text or "_" in text or text.isupper() or bool(
            re.fullmatch(r"[A-Za-z0-9]{12}", text)
        )
    return False


def store_id_from_text(text: str) -> str:
    """从 Microsoft Store 链接/ID 中提取产品 ID（如 9NBLGGH4NNS1）。"""
    text = (text or "").strip()
    m = re.search(r"(?:apps\.microsoft\.com/(?:detail|store)/[^/\s]*/)?([A-Z0-9]{12})(?:[/?#]|$)",
                  text, re.I)
    if m and re.fullmatch(r"[A-Z0-9]{12}", m.group(1) or "", re.I):
        return m.group(1).upper()
    m = re.search(r"productid[=/]([A-Z0-9]{12})", text, re.I)
    if m:
        return m.group(1).upper()
    if re.fullmatch(r"[A-Z0-9]{12}", text, re.I) and any(c.isdigit() for c in text):
        return text.upper()
    return ""


def package_id_variants(pkg_id: str) -> list[str]:
    """生成一个包 ID 的兼容变体，用于跨源/跨格式匹配。

    覆盖 winget（Publisher.Product）、choco/scoop（小写短名）、
    Microsoft Store（12 位产品 ID）等常见写法。
    """
    pkg_id = (pkg_id or "").strip()
    if not pkg_id:
        return []
    variants: list[str] = [pkg_id]
    for item in (
        pkg_id.lower(),
        pkg_id.replace(" ", ""),
        pkg_id.split(".")[-1],
        pkg_id.split(".")[-1].lower(),
        re.sub(r"[^A-Za-z0-9]", "", pkg_id).lower(),
    ):
        if item and item not in variants:
            variants.append(item)
    return variants