# 一键构建 Windows EXE
# 用法：powershell -ExecutionPolicy Bypass -File .\build.ps1
#      powershell -ExecutionPolicy Bypass -File .\build.ps1 -OneFile

param(
    [switch]$OneFile,
    [switch]$SkipInstall,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "[1/4] 检查 Python 环境..." -ForegroundColor Cyan
& $Python --version
if ($LASTEXITCODE -ne 0) { throw "未找到可用的 Python，请先安装 Python 3.10+" }

if (-not $SkipInstall) {
    Write-Host "[2/4] 安装依赖（PySide6 + PyInstaller）..." -ForegroundColor Cyan
    & $Python -m pip install --upgrade pip | Out-Null
    & $Python -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw "依赖安装失败" }
} else {
    Write-Host "[2/4] 跳过依赖安装" -ForegroundColor Yellow
}

Write-Host "[3/4] 生成应用图标..." -ForegroundColor Cyan
& $Python assets\make_icon.py

Write-Host "[4/4] 开始打包..." -ForegroundColor Cyan
if ($OneFile) {
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name "KXW SOFTWARE STORE" `
        --icon "assets\app.ico" `
        --add-data "assets\app.ico;assets" `
        main.py
    $exe = Join-Path $root "dist\KXW SOFTWARE STORE.exe"
} else {
    & $Python -m PyInstaller --noconfirm --clean build.spec
    $exe = Join-Path $root "dist\KXW SOFTWARE STORE\KXW SOFTWARE STORE.exe"
}

if (Test-Path -LiteralPath $exe) {
    Write-Host "构建完成：$exe" -ForegroundColor Green
    Start-Process explorer.exe -ArgumentList "/select,`"$exe`""
} else {
    throw "构建失败，未找到输出文件"
}