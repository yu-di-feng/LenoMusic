# ============================================================================
# apply-framework-fix.ps1 — 把 macOS 适配期间做的**框架修复**打进 Windows SDK
#
# 修了什么（4 个文件，全部是跨平台改动，mac 专属部分走平台分支、对 Windows 无影响）：
#   sdl_core.leno   EventType 补 TEXT_EDITING（IME 组词事件；官方 0.5.3 没有它 ⇒ 事件被静默丢弃）
#   sdl_event.leno  新增 isTextEditing()；text() 对组词事件放行（text 指针同偏移 ✓）
#   sdl_edit.leno   Edit 跟踪 IME 组词态：组词中的 RETURN/SPACE 不触发 on_enter
#   sdl_window.leno 焦点链里 Edit 的 SPACE 不再当"激活"（空格是普通字符，不该提交输入）
#
# 不修的后果：中文输入法打字时，选候选词的回车/空格会误触发"回车提交"（搜索框 = 搜索自己跑起来）。
#
# 用法（在仓库根目录或本目录下均可）：
#   powershell -ExecutionPolicy Bypass -File windows-kit\apply-framework-fix.ps1
#   可选参数：-LenoDir <SDK 根目录>（默认仓库同级 ..\Leno，与 tools\release.ps1 同一约定）
# ============================================================================

param(
    [string]$LenoDir = ''
)

$ErrorActionPreference = 'Stop'
$kit = Split-Path $Script:MyInvocation.MyCommand.Path -Parent
$repo = Split-Path $kit -Parent

function Fail([string]$Message) {
    Write-Host ("[framework-fix] FAIL: " + $Message) -ForegroundColor Red
    exit 1
}

if ($LenoDir -eq '') {
    # 与 tools/release.ps1 同一约定：SDK 在仓库同级 ..\Leno
    $LenoDir = Join-Path $repo '..\Leno'
}
$LenoDir = (Resolve-Path $LenoDir -ErrorAction SilentlyContinue).Path
if (-not $LenoDir) { Fail "找不到 SDK 目录，请用 -LenoDir 指定（LenoLang 发行包根目录）" }

# ---- 定位 leno_module\LenoSDL3\lib ----------------------------------------
# 常见布局：<SDK>\build\leno_module\... 或 <SDK>\leno_module\...；都不在就全盘搜一次
$candidates = @(
    (Join-Path $LenoDir 'build\leno_module\LenoSDL3\lib'),
    (Join-Path $LenoDir 'leno_module\LenoSDL3\lib')
)
$libDir = $null
foreach ($c in $candidates) {
    if (Test-Path (Join-Path $c 'sdl_core.leno')) { $libDir = $c; break }
}
if (-not $libDir) {
    $hit = Get-ChildItem -Path $LenoDir -Recurse -Filter 'sdl_core.leno' -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -like '*LenoSDL3\lib*' } | Select-Object -First 1
    if ($hit) { $libDir = $hit.DirectoryName }
}
if (-not $libDir) { Fail "SDK 里找不到 leno_module\LenoSDL3\lib\sdl_core.leno（$LenoDir）" }
Write-Host "[framework-fix] SDK lib: $libDir"

# ---- 备份 + 覆盖 ------------------------------------------------------------
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $kit ("backup-" + $stamp)
New-Item -ItemType Directory -Path $backup -Force | Out-Null

$files = @('sdl_core.leno', 'sdl_event.leno', 'sdl_edit.leno', 'sdl_window.leno')
foreach ($f in $files) {
    $src = Join-Path $kit "framework-fix\leno_module\LenoSDL3\lib\$f"
    $dst = Join-Path $libDir $f
    if (-not (Test-Path $src)) { Fail "套件缺文件：$src" }
    if (-not (Test-Path $dst)) { Fail "SDK 里没有 $dst（SDK 版本可能过旧，需 0.5.3+）" }

    # 已打过补丁就跳过（幂等 ✓ 以 TEXT_EDITING 枚举为标记）
    $marked = Select-String -Path $dst -Pattern 'TEXT_EDITING' -SimpleMatch -Quiet
    if ($marked) { Write-Host "[framework-fix] $f 已含修复，跳过" ; continue }

    Copy-Item $dst (Join-Path $backup $f) -Force
    Copy-Item $src $dst -Force
    Write-Host "[framework-fix] 已更新 $f（原文件备份在 $backup）"
}

# ---- 验证：用修过的 SDK 编译检查本仓库的应用源码 -----------------------------
$gui = Join-Path $repo 'musicdl_gui.leno'
$lenoExe = Join-Path $LenoDir 'build\leno.exe'
if ((Test-Path $gui) -and (Test-Path $lenoExe)) {
    Push-Location $repo
    try {
        & $lenoExe --check musicdl_gui.leno *> $null
        if ($LASTEXITCODE -ne 0) { Fail "编译检查未通过 —— 应用源码与 SDK 不匹配？" }
        Write-Host "[framework-fix] 编译检查通过（musicdl_gui.leno ✓）" -ForegroundColor Green
    } finally { Pop-Location }
} else {
    Write-Host "[framework-fix] 跳过编译检查（仓库里没有 musicdl_gui.leno 或 leno.exe）"
}

Write-Host "[framework-fix] 完成。下一步：跑 tools\release.ps1 打包发布。" -ForegroundColor Green
