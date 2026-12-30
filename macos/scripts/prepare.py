"""在工作副本中应用可重复的 macOS 补丁，只修改工作副本。"""

import os
import platform
import re
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns, rmtree

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
w = ROOT / "work"
lang = ROOT / "src/LenoLang"
ref = ROOT / "src/port-reference/LenoLang/build/leno_module"
m = w / "build/leno_module"
app = w / "app"
for d in [w / "src", m, app]:
    if d.exists():
        rmtree(d)
copytree(lang / "src", w / "src")
for f in [*lang.glob("sources_*.txt"), lang / "build.sh", lang / "build_vm.sh"]:
    copy2(f, w / f.name)
copytree(
    lang / "build/leno_module",
    m,
    ignore=ignore_patterns(
        "android", "linux", "win", "*.so", "*.dll", "*.exe", "*.lenb"
    ),
)
# 构建检出的代码，包括未提交的修改。不要把下载目录、整个 Git 仓库或 macos/ 递归复制进来。
project = ROOT.parent
app.mkdir(parents=True)
for source in [
    *project.glob("*.leno"),
    project / "leno.toml",
    project / "resource.toml",
]:
    copy2(source, app / source.name)
# plugins/（sources.bin 音源模块包）必须进应用资源，缺失时搜索无音源可用。
for folder in ["lib", "images", "test", "plugins"]:
    copytree(
        project / folder,
        app / folder,
        ignore=ignore_patterns(".lenocache", "*.lenb", ".DS_Store"),
    )


def change(path, a, b):
    s = path.read_text()
    if s.count(a) != 1:
        raise RuntimeError(f"补丁上下文不匹配 {path}: {a[:70]}")
    path.write_text(s.replace(a, b))


# LenoLang main（5106b8b4）已原生包含 mac 库分支、变参 setopt、IME 组词态与
# setDownloadTimeouts ⇒ 不再从 port-reference 拷贝模块源码（ref 是 v0.2.11 时代的
# Intel 适配，反而落后）；仅保留 ref 的 sdl_core 用于提取 SDL_CreateProperties 属性块。
ref_sdl_core = (ref / "LenoSDL3/lib/sdl_core.leno").read_text()
# main 的 toml 仍无 mac 平台键（原生库按平台分目录由本脚本补声明）
for name in ["LenoMusic", "LenoSDL3", "LenoImage", "LenoCrypto", "LenoZlib"]:
    toml = m / name / "leno.toml"
    toml.write_text(
        re.sub(
            r'(?m)^linux\s*= "lib/linux/(.+?)\.so"$',
            r'\g<0>\nmac   = "lib/mac/\1.dylib"',
            toml.read_text(),
        )
    )
core = m / "LenoSDL3/lib/sdl_core.leno"
prev = ref_sdl_core
props = prev[
    prev.index("    i32  SDL_CreateProperties()") : prev.index(
        "    void SDL_DestroyProperties(i32 props)"
    )
    + len("    void SDL_DestroyProperties(i32 props)")
]
change(core, "clib sdl3 {", "clib sdl3 {\n" + props)
for fn in ("libDir", "libPath", "libBare"):
    sig = "export func " + fn + "("
    original = core.read_text().split(sig)[1].splitlines()[0]
    macline = next(
        l
        for l in prev.split(sig)[1].split("    return ")[0].splitlines()
        if '== "macos"' in l
    )
    change(core, sig + original, sig + original + "\n" + macline)
window = m / "LenoSDL3/lib/sdl_window.leno"
change(
    window,
    "bool waylandHd = _isWaylandHidpiPlatform()",
    'bool waylandHd = _isWaylandHidpiPlatform() or (_os() == "macos" and _densForce <= 0.0)',
)
change(
    window,
    "        Size actualSz = getSize()",
    """        Size actualSz = getSize()
        // Cocoa 窗口同步后才可可靠获取 backing scale。事件继续使用逻辑点。
        if _os() == "macos" and _densForce <= 0.0 and actualSz.w > 0 {
            Size backing = getSizeInPixels()
            float ratio = _float(backing.w) / _float(actualSz.w)
            if ratio >= 1.0 and ratio <= 4.0 {
                _rdens = ratio
                fnt.set_ui_density(_rdens)
            }
        }""",
)
# macOS 红绿灯占位：fullSizeContentView 下原生三键画在标题栏左侧（约 7..60pt），
# 自绘标题默认从 titlePad 起画会与它重叠 ⇒ macOS 下标题整体让开 78pt。
change(
    m / "LenoSDL3/lib/sdl_titlebar.leno",
    """        // 标题文字区域：在中间控件和按钮组之间的空白处居中
        float titleLeft = x + titlePad
        float titleRight = w - titlePad""",
    """        // 标题文字区域：在中间控件和按钮组之间的空白处居中
        float titleLeft = x + titlePad
        if _os() == "macos" { titleLeft = titleLeft + 78.0 }
        float titleRight = w - titlePad""",
)
# SDK 遗漏：g_lib 已 thread_local（2026-12-07），但 g_wrap/g_collect 还是模块级 var。
# clib 句柄从工作线程写入模块槽会触发跨堆屏障（抛错）⇒ 插件 collect() 拿不到库对象，
# 回退到无 WRITEFUNCTION 的裸 perform ⇒ 响应体落到 stdout、搜索解析 0 行。
# dlopen 句柄每线程各一份最稳（与 g_lib 同口径）。
curl_core = m / "LenoWeb/lib/web_curl_core.leno"
change(curl_core, "curlwrap g_wrap = null", "thread_local curlwrap g_wrap = null")
change(curl_core, "curlcollect g_collect = null", "thread_local curlcollect g_collect = null")
# ★ 2026-12-30：tried 标志漏改 ⇒ 更隐蔽的并发翻车：线程 A 首次 wrap() 成功后把
#   模块级 g_wrap_tried 写成 true，其余线程一看 tried=true 直接返回自己 thread_local
#   的 null 句柄 ⇒ 回退无 WRITEFUNCTION 的裸 perform、响应体落 stdout。GUI 里表现为
#   并行搜索只有一个源有结果（"量少"）、多路下载 worker 除第一个线程外全部
#   "取直链失败"。tried 必须与句柄同口径（crypto_fast.g_tried 早就是这么做的）。
change(curl_core, "bool g_wrap_tried = false", "thread_local bool g_wrap_tried = false")
change(curl_core, "bool g_collect_tried = false", "thread_local bool g_collect_tried = false")
# LenoWeb 的 mac lib() 默认加载随包 libcurl.dylib（独立副本），而 sdl3_native 里
# 的 l3_curl_* 包装 dlopen 系统 /usr/lib/libcurl.4.dylib —— 同一 easy handle 跨
# 两个 libcurl 实例调用 curl_easy_perform 必崩（SIGSEGV）。系统优先 ⇒ 全进程单实例。
change(
    m / "LenoWeb/lib/web_curl_core.leno",
    """            case "macos" {
                try { g_lib = ffi.load("mac/libcurl.dylib") }
                catch e1 {
                    try { g_lib = ffi.load("libcurl.dylib") }
                    catch e2 {
                        try { g_lib = ffi.load("libcurl.4.dylib") }
                        catch e3 {
                            try { g_lib = ffi.load("/usr/lib/libcurl.4.dylib") }
                            catch e4 { g_lib = ffi.load("/opt/homebrew/opt/curl/lib/libcurl.4.dylib") }
                        }
                    }
                }""",
    """            case "macos" {
                // macOS 适配：系统 libcurl（dyld 共享缓存）优先，见文件头 prepare 补丁说明
                try { g_lib = ffi.load("/usr/lib/libcurl.4.dylib") }
                catch e0 {
                    try { g_lib = ffi.load("mac/libcurl.dylib") }
                    catch e1 {
                        try { g_lib = ffi.load("libcurl.dylib") }
                        catch e2 {
                            try { g_lib = ffi.load("libcurl.4.dylib") }
                            catch e3 { g_lib = ffi.load("/opt/homebrew/opt/curl/lib/libcurl.4.dylib") }
                        }
                    }
                }""",
)
# macOS 适配：远端 sources-manifest 的 sources.bin 是旧 SDK 编译的（内嵌 web_curl_core
# 的 g_wrap/g_collect 非 thread_local）⇒ 工作线程里 collect() 跨堆写入被 VM 屏障拦下、
# 回退无 WRITEFUNCTION 的裸 perform ⇒ 响应体落 stdout、搜索 0 行。本包自带用当前 SDK
# 重建的模块包（ABI 2 + thread_local），先锁死本地；上游用新 SDK 重建后再放开。
change(
    app / "lib/core/plugin_provider.leno",
    """export func check_sources_update(): Array[string] {
    Array[string] urls = [""",
    """export func check_sources_update(): Array[string] {
    return ["up-to-date", "local"]       // macOS 适配：见 prepare.py 补丁说明
    Array[string] urls = [""",
)
# 跳过 Linux 库探测，系统 libiconv 位于 dyld 共享缓存。
change(
    m / "LenoWeb/lib/web_charset.leno",
    "func _iconvLib(): iconv_charset {",
    """func _iconvLib(): iconv_charset {
    if _os() == "macos" { return ffi.load("/usr/lib/libiconv.dylib") }""",
)
change(
    app / "musicdl_gui.leno",
    'outdir = dirs.script_dir() + _sep() + "downloads"',
    'outdir = dirs.join(_homedir(), "Music", "LenoMusic")',
)
change(
    app / "musicdl_gui.leno",
    'if cfg.outdir != "" { outdir = cfg.outdir }',
    """if cfg.outdir != "" { outdir = cfg.outdir }
        else { dirs.mkdir_p(outdir) }""",
)
# 使用标准应用包，不在 Mach-O 签名后附加资源，也不依赖从 Finder 启动时的工作目录。
vm = w / "src/vm_main.c"
vm_patch = r"""#if defined(__APPLE__) && defined(LENO_MUSIC_BUNDLE)
    char *last = strrchr(exe_path, '/');
    if (!last) return 1;
    *last = 0;
    char resource[MAX_PATH_LEN], resolved[MAX_PATH_LEN], code[MAX_PATH_LEN];
    if (snprintf(resource, sizeof resource, "%s/../Resources", exe_path) >= (int)sizeof resource ||
        !realpath(resource, resolved) ||
        snprintf(code, sizeof code, "%s/musicdl_gui.lenb", resolved) >= (int)sizeof code) {
        fprintf(stderr, "LenoMusic: unable to locate bundle resources\n");
        return 1;
    }
    g_packaged_mode = 1;
    vm_set_res_dir(resolved);
    setvbuf(stdout, NULL, _IOLBF, 0);
    fprintf(stderr, "[LenoMusic] __ARCH__ / %s\n", code);
    return lenolang_run_lenb(code);
#endif
    unsigned char* embedded_data = NULL;"""
change(vm, "    unsigned char* embedded_data = NULL;", vm_patch.replace("__ARCH__", platform.machine()))
# 仅对应用运行时生效。让本机动态加载器从签名包内加载，杜绝使用工作目录或源码库。
ffi = w / "src/module/ffi/ffi.c"
change(
    ffi,
    "    /* 1) 直接尝试加载给定路径 */",
    r"""#if defined(__APPLE__) && defined(LENO_MUSIC_BUNDLE)
    char local[MAX_PATH_LEN];
    const char *name = strrchr(path, '/');
    name = name ? name + 1 : path;
    if (strstr(name, ".dylib") && strncmp(path, "/usr/lib/", 9) != 0) {
        snprintf(local, sizeof local, "@executable_path/../Frameworks/%s", name);
        path = local;
    }
#endif
    /* 1) 直接尝试加载给定路径 */""",
)
# 与原有 DSEARCH 一起使用。仅查目录信息，避免测试时访问媒体端点。
change(
    app / "lib/ui/search_page.leno",
    "        int total = searchRowsA.len()",
    r"""        if _env("DSEARCH") != null and _env("DSEARCH_METADATA_ONLY") != null {
            print("[metadata] 仅测试目录搜索，跳过媒体探测\n")
            finish_search(searchRowsA)
            return
        }
        int total = searchRowsA.len()""",
)
# v0.2.15 音源插件化后 dl_engine.search_source 不复存在（搜索行由 provider 线程产出），
# 每源行数诊断随 search_page 的 DSEARCH 钩子一并覆盖，此钩子退役。
# 标准 macOS 快捷键，保留 Ctrl 作为兼容方式。
edit = m / "LenoSDL3/lib/sdl_edit.leno"
ctrl = "bool ctrl = (mod & 64) != 0 or (mod & 128) != 0"
if edit.read_text().count(ctrl) != 2:
    raise RuntimeError("快捷键补丁与当前 SDL 模块不兼容")
edit.write_text(
    edit.read_text()
    .replace(ctrl, ctrl + " or (mod & 0x0C00) != 0")
    .replace('shortcut: "Ctrl+', 'shortcut: "⌘')
)
copy2(ROOT / "native/desktop.leno", app / "desktop.leno")
# v0.2.15 起 reveal/openfolder 已原生含 macos 分支，macui 包装退役；
# 仅 musicdl_gui 仍用 macui（Dock 重开监听）。lib/ui 下相对导入需 ../../ 才到 app 根。
change(app / "musicdl_gui.leno", "import dirs\n", 'import dirs\nimport "./desktop.leno" as macui\n')
gui = app / "musicdl_gui.leno"
change(
    gui,
    "        win.setMinSize(780, 460)",
    """        win.setMinSize(780, 460)
        macui.listen()""",
)
change(
    gui,
    "    func onTick() {",
    r"""    func onTick() {
        if macui.reopened() {
            win.show()
            win.raise()
            winShown = true
            SDL3.markFrameRedraw()
            if _env("DEXIT") != null { print("[mac] 已处理 Dock 重新打开请求\n") }
        }""",
)
change(
    gui,
    "            } else if tray.takeShow() {\n                win.show()",
    "            } else if tray.takeShow() {\n                win.show()\n                win.raise()",
)
# 保持系统 TLS 证书和主机名校验。
for path in app.rglob("*.leno"):
    s = path.read_text()
    if ".setSSLVerify(false, false)" in s:
        path.write_text(
            s.replace(".setSSLVerify(false, false)", ".setSSLVerify(true, true)")
        )
# 音源自 v0.2.15 起拆到加密模块包（plugins/sources.bin），仓库内已无音源源码可打补丁。
