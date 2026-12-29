# Windows 构建套件

把 macOS 适配期间做的全部改动带到 Windows：**应用层**（暗黑主题 / 格式选择修复 / IME 修复的应用侧）+ **框架层**（LenoLang SDK 的 IME 组词态修复）。

## 前置条件

- Windows 10/11（x64）
- LenoLang SDK 0.5.3+（与仓库同级放在 `..\Leno`，和 `tools\release.ps1` 同一约定；不是这个位置就用 `-LenoDir` 指定）

## 步骤

```powershell
# 1) 应用层文件已随套件带好（app\ 下 6 个 .leno + 11 个图标）——
#    套件若是独立拷贝过来的，先把它们覆盖进仓库对应位置：
Copy-Item windows-kit\app\*.leno .
Copy-Item windows-kit\app\images\*.png images\ -Force

# 2) 把框架修复打进 Windows SDK（带备份、幂等、自动编译检查）：
powershell -ExecutionPolicy Bypass -File windows-kit\apply-framework-fix.ps1

# 3) 打包发布（打包 + 干净环境启动门禁 + 原生 DLL 依赖扫描）：
powershell -ExecutionPolicy Bypass -File tools\release.ps1
```

产物：`dist\LenoMusic.exe`（单文件，双击即用）。

## 套件里是什么

| 内容 | 说明 |
|---|---|
| `app\*.leno`（6 个） | musicdl_gui / search_page / player_bar / dl_window / dl_settings_win / dl_about_win —— 暗黑主题全套 + 格式选择修复 + 搜索时序修复 |
| `app\images\*.png`（11 个） | 暗黑主题下重新提亮的图标（播放/循环/下载/文件夹等） |
| `framework-fix\...\lib\*.leno`（4 个） | LenoLang SDK 修复：`TEXT_EDITING` 事件类型、`isTextEditing()`、Edit 组词态跟踪、SPACE 不当"激活"——**不打的后果：中文输入法选候选词（回车/空格）会误触发搜索** |
| `apply-framework-fix.ps1` | 上面的第 2 步：定位 SDK → 备份原文件 → 覆盖 → `--check` 验证 |

## 说明

- 框架 4 文件 = 官方 0.5.3 + mac 适配补丁 + IME 修复；mac 专属部分走平台分支，对 Windows 无影响。脚本以 `TEXT_EDITING` 枚举为标记，重复执行安全。
- Windows 版**不需要** mac 那套 FFI/dylib 补丁（x64 变参调用约定与 mac 不同，官方 SDK 直接可用）。
- 原生 DLL（SDL3 等）来自 Windows 版 SDK 发行包，不用重编；`release.ps1` 会扫描 exe 的 DLL 导入表防止漏带运行库。
