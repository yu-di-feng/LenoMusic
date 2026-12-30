#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
ref=src/port-reference/native-src
out=work/lib
mkdir -p "$out"
build_lib() {
    local lib="$1"
    shift
    clang -arch "$(uname -m)" -dynamiclib -O2 -install_name "@rpath/$lib.dylib" -o "$out/$lib.dylib" "$@"
}
# SDK main 的 mac 补充源码（标题栏/缩放/回调规避）不带可见性标注 ⇒ 单独编
# 目标文件（默认可见），再与带 -fvisibility=hidden 的基础源码链入同一 dylib。
# LenoWeb 的 curl 变参包装（l3_curl_setopt_* / l3_curl_getinfo_ptr）同理：
# web_curl_core 会到 sdl3_native.dylib 里找这几个符号，缺了 HTTP 全线报 dlsym 错。
macsrc="$PWD/src/LenoLang/build/leno_module/LenoSDL3/native/macos"
websrc="$PWD/src/LenoLang/build/leno_module/LenoWeb/native/macos"
mkdir -p work/obj-mac
clang -arch "$(uname -m)" -c -O2 -o work/obj-mac/hidpi_titlebar.o "$macsrc/hidpi_titlebar.c"
clang -arch "$(uname -m)" -c -O2 -o work/obj-mac/callback_wx.o "$macsrc/callback_wx_workarounds.c"
clang -arch "$(uname -m)" -c -O2 -o work/obj-mac/curl_variadic_wrappers.o "$websrc/curl_variadic_wrappers.c"
build_lib sdl3_native -fvisibility=hidden \
    "$ref/LenoSDL3/src/sdl3_native.c" \
    work/obj-mac/hidpi_titlebar.o \
    work/obj-mac/callback_wx.o \
    work/obj-mac/curl_variadic_wrappers.o
build_lib crypto_native -fvisibility=hidden "$ref/LenoCrypto/src/crypto_native.c"
build_lib image_native -fvisibility=hidden "$ref/LenoImage/src/image_native.c"
build_lib zlib_native native/zlib_native.c -lz
build_lib miniaudio native/history/miniaudio_dll.c -lpthread -framework CoreAudio -framework AudioToolbox -framework CoreFoundation
build_lib LenoMac -fobjc-arc native/desktop.m -framework AppKit

# LenoWeb 随包的 mac/libcurl.dylib 是一份独立 libcurl 副本：插件用它创建 easy
# handle、l3_curl_* 包装用系统 /usr/lib/libcurl.4.dylib 执行 ⇒ 跨实例必崩。
# 换成系统 libcurl 的 re-export 壳，所有加载路径归到同一实例（共享缓存）。
clang -arch "$(uname -m)" -dynamiclib -install_name "@rpath/libcurl.dylib" \
    -o "$out/libcurl.dylib" \
    -Wl,-reexport_library "$(xcrun --show-sdk-path)/usr/lib/libcurl.tbd"
