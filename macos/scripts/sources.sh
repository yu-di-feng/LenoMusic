#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p src native/history
checkout_source() {
    local path="$1" repo="$2" revision="$3"
    if [[ ! -d "$path/.git" ]]; then
        git clone --filter=blob:none --no-checkout "https://github.com/$repo.git" "$path"
        if [[ "$repo" == jarodHAN/* ]]; then
            git -C "$path" sparse-checkout set --cone LenoLang native-src
        fi
        git -C "$path" checkout --detach "$revision"
    fi
    if [[ "$(git -C "$path" rev-parse HEAD)" != "$revision" ]]; then
        echo "$path 版本与锁定提交不一致。已保留当前仓库。"
        exit 1
    fi
    echo "$repo $revision"
}
checkout_source src/LenoLang cheng8214/LenoLang 92c54dda71a0c9d5022b832a626ae995c65041f2
checkout_source src/port-reference jarodHAN/LenoMusic-macos 9105624dda75e26acd49d78bc677de1e75980a15
# ★ Apple Silicon（arm64）构建：上游 0.5.3 之后合入的 ARM64/macOS FFI 修复
#   （9da5a453 修汇编桩收尾弹栈错位 + Darwin 栈布局；abe4bd89 变参 FFI + 中文字体回退）。
#   已把两个提交触及的文件落成一份补丁；已应用时 --check 失败则跳过（幂等）。
for p in "$PWD"/scripts/patches/0003-arm64-macos-ffi-fixes.patch; do
    if git -C src/LenoLang apply --check "$p" 2>/dev/null; then
        git -C src/LenoLang apply "$p" && echo "已应用补丁 $(basename "$p")"
    else
        echo "补丁已在位：$(basename "$p")"
    fi
done
history=44d187c1bbd206b84d79faa03f3e455ff48dd249
for file in miniaudio.h miniaudio_dll.c stb_vorbis.c; do
    blob="$history:build/leno_module/LenoMusic/src/$file"
    expected=$(git -C src/LenoLang rev-parse "$blob")
    dest="native/history/$file"
    if [[ ! -e "$dest" ]]; then
        git -C src/LenoLang show "$blob" >"$dest.new"
        mv "$dest.new" "$dest"
    fi
    [[ $(git hash-object "$dest") == "$expected" ]] || { echo "历史源码校验失败 $file"; exit 1; }
    echo "$file $expected"
done
