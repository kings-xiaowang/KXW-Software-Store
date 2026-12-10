# KXW SOFTWARE STORE

Windows 11 深色科技风的**多源软件应用市场**，基于 Python + PySide6 从零实现。界面以深蓝渐变为主体，没有首页大横幅，只用「精选卡片 + 搜索 + 分类」直达软件。

集成的软件源：

| 来源 | 搜索 / 详情 | 安装 / 升级 / 卸载 | 说明 |
| --- | --- | --- | --- |
| WinGet | `winget search` / `winget show` | `winget install / upgrade / uninstall` | Windows 11 自带 |
| Microsoft Store | `winget --source msstore` | 同左（`--source msstore`） | 支持 12 位产品 ID 与 Store 链接 |
| Chocolatey | 官方 OData 社区源（HTTP，无需本地 choco） | `choco install / upgrade / uninstall` | 未装 choco 时仍可浏览，安装前提示 |
| Scoop | `scoop search` + 本地 bucket 清单 | `scoop install / update / uninstall` | 未安装时标记为「未安装」 |

## 功能

- **全部软件（默认首页）**：启动即展示 **16,900+ 款**软件——WinGet 社区源的全量索引。winget 没有“列出全部”的命令，但单字母查询会返回该字母命中的完整结果集，因此程序用 `a-z + 0-9` 并发检索（6 线程）再做并集去重，约 13 秒抓完全量。结果缓存到本地，之后**秒开**；缓存超过 6 小时才在后台刷新。
- **输入即筛选**：在全量目录里直接敲关键词，本机即时过滤（220ms 防抖），不联网、不等待；按回车才到四个软件源联网检索更多结果。
- **懒加载浏览**：卡片按每批 30 张随滚动追加，单次最多渲染 600 张（避免上万控件拖慢界面），超出时提示用分类或关键词缩小范围。
- **多源并行搜索**：每个来源独立线程，结果逐个回流（流式刷新），互不阻塞；单个来源超时或报错不会影响其他来源。单源最多取 **80 条**。
- **词级扩展召回**：整句检索结果不足时自动拆词做并集检索（最多 3 个词）并去重合并。例如 `python ide` 整句 0 条 → 扩展后 80 条；`visual studio code` 4 条 → 80 条。命中整句的结果排在前面，扩展结果靠后。
- **包 ID 兼容**：支持 `Microsoft.VisualStudioCode`、`vscode`、`9NBLGGH4NNS1`、`https://apps.microsoft.com/detail/9nblggh4nns1` 以及 `winget:` / `choco:` / `scoop:` / `store:` 前缀强制指定来源。
- **准确的 CLI 解析**：针对 winget / scoop 的空格对齐表格、Chocolatey 的 OData XML 分别写了容错解析器，处理 ANSI 控制符、进度方块、本地化表头与截断名称。
- **软件信息与封面**：详情页拉取发布者、版本、许可、官网、标签、长简介；图标优先使用来源提供的 `iconUrl`（Chocolatey），否则生成与来源配色一致的渐变字母图标，并落盘缓存。
- **分类与筛选**：按名称/简介/标签自动归类到开发工具、浏览器、办公效率等 11 个分类，支持分类 Chip 与来源 Chip 双重过滤。
- **一键安装 + 实时进度**：真实调用系统包管理器；逐行解析输出得到百分比、已下载体积与速度。winget 在管道模式下不输出进度条，因此额外监控临时下载目录与远端 `Content-Length` 估算真实下载速度与进度。
- **任务中心**：并发上限可配、排队、取消（结束进程树）、重试、移除、查看完整日志，任务状态实时同步到详情页。
- **软件更新**：聚合 `winget upgrade` / `choco outdated` / `scoop status`，支持单个升级与全部升级。
- **安装记录**：SQLite 落盘，记录时间、软件、来源、版本、动作、结果、失败原因，可清空。
- **软件源管理**：检测可执行文件与版本、启用/停用参与搜索、一键复制各来源安装命令。
- **搜索失败诊断**：结果为空时展示逐源状态（正常/受限/未安装）与错误原因，并给出排查方向。
- **异常兜底**：全局异常钩子写入日志并弹窗提示；子进程输出解码失败、网络超时、窗口关闭竞态均已处理。

## 界面

- 左侧 232px 侧边栏：品牌标识 + 全部软件 / 更新 / 任务 / 记录 / 软件源。
- 顶部一体化搜索框（聚焦高亮）、软件源就绪数、任务入口。
- 主区域：分类 Chip、来源 Chip、卡片网格（按窗口宽度 1–6 列自适应，分批渲染，上百张卡片也不卡）。
- 详情页：头部信息卡 + 操作按钮、六宫格信息、简介卡、进度卡（进度条 / 速度 / 日志）。

## 运行

```powershell
# 1. 安装依赖
python -m pip install -r requirements.txt

# 2. 启动
python main.py
```

要求 Windows 10/11 + Python 3.10+，建议 Python 3.11/3.13。

## 打包 EXE

```powershell
# 单目录版本（启动更快，推荐）
powershell -ExecutionPolicy Bypass -File .\build.ps1

# 单文件版本
powershell -ExecutionPolicy Bypass -File .\build.ps1 -OneFile
```

产物：`dist\KXW SOFTWARE STORE\KXW SOFTWARE STORE.exe`（单文件版为 `dist\KXW SOFTWARE STORE.exe`）。
`build.spec` 已排除 WebEngine / Qt3D / QtMultimedia / numpy 等无关模块，并带图标与版本信息位。

已在本机验证：Python 3.13.16 + PySide6 6.12.1 + PyInstaller 6.22.3 打包成功，产物约 98 MB，双击可正常启动。

## 项目结构

```
KXW-Software-Store/
├── main.py                    # 启动入口
├── kxw/
│   ├── app.py                 # QApplication 装配、日志、异常钩子
│   ├── config.py              # 路径、分类、JSON 设置持久化
│   ├── models.py              # Package / Task 数据模型
│   ├── utils.py               # 输出清洗、单位换算、分类推断、ID 变体
│   ├── proc.py                # 命令定位、编码解码、静默执行、进程树结束
│   ├── async_utils.py         # Qt 线程池任务包装
│   ├── search.py              # 多源并行搜索服务 + 词级扩展召回 + 内置目录
│   ├── installer.py           # 任务调度、进度解析、下载监控
│   ├── catalog.py             # 全量软件目录抓取、缓存与增量回传
│   ├── db.py                  # SQLite 安装记录
│   ├── icons.py               # 图标下载缓存 + 渐变字母图标
│   ├── theme.py               # 调色板与全局 QSS
│   ├── sources/
│   │   ├── base.py            # 软件源接口
│   │   ├── winget.py          # WinGet + Microsoft Store
│   │   ├── choco.py           # Chocolatey（OData + CLI）
│   │   └── scoop.py           # Scoop
│   └── ui/
│       ├── main_window.py     # 主窗口、导航、搜索、状态
│       ├── context.py         # 页面共享上下文
│       ├── widgets.py         # 卡片、网格、Chip、诊断面板、Toast
│       ├── discover.py        # 发现/搜索结果
│       ├── detail.py          # 详情与安装进度
│       ├── updates.py         # 更新
│       ├── tasks.py           # 任务中心
│       ├── records.py         # 安装记录
│       └── sources.py         # 软件源管理
├── assets/                    # 图标生成脚本与产物
├── tools/                     # 冒烟测试、离屏截图
├── build.spec / build.ps1     # PyInstaller 配置与一键打包
└── requirements*.txt
```

## 本地数据

全部保存在 `%LOCALAPPDATA%\KXWStore`：

- `config.json`：启用的来源、并发数、窗口尺寸、上次搜索
- `catalog.json`：全量软件目录缓存（约 1.1 MB，16,900+ 条）
- `store.db`：安装记录（WAL 模式）
- `icons/`：图标缓存
- `logs/app.log`：运行日志

卸载时删除该目录即可完全清理。

## 使用说明与限制

- 部分软件安装需要管理员权限，会由系统弹出 UAC；若失败，任务中心会给出「需要管理员权限」的诊断。
- Chocolatey 未安装时仍可搜索和查看详情，但点击安装会提示先执行安装命令（详情页/软件源页可一键复制）。
- Microsoft Store 搜索依赖系统区域与商店源可用性，某些应用在部分区域检索不到属于系统行为。
- 安装进度依赖包管理器输出；winget 管道模式不打印进度条时，用临时目录监控估算速度，无法获取总大小时进度条为不确定态而不是伪造百分比。