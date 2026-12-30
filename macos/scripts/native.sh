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
macsrc="$PWD/src/LenoLang/build/leno_module/LenoSDL3/native/macos"
mkdir -p work/obj-mac
clang -arch "$(uname -m)" -c -O2 -o work/obj-mac/hidpi_titlebar.o "$macsrc/hidpi_titlebar.c"
clang -arch "$(uname -m)" -c -O2 -o work/obj-mac/callback_wx.o "$macsrc/callback_wx_workarounds.c"
build_lib sdl3_native -fvisibility=hidden \
    "$ref/LenoSDL3/src/sdl3_native.c" \
    work/obj-mac/hidpi_titlebar.o \
    work/obj-mac/callback_wx.o
build_lib crypto_native -fvisibility=hidden "$ref/LenoCrypto/src/crypto_native.c"
build_lib image_native -fvisibility=hidden "$ref/LenoImage/src/image_native.c"
build_lib zlib_native native/zlib_native.c -lz
build_lib miniaudio native/history/miniaudio_dll.c -lpthread -framework CoreAudio -framework AudioToolbox -framework CoreFoundation
build_lib LenoMac -fobjc-arc native/desktop.m -framework AppKit
