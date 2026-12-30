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
# LenoLang 锁 main 最新而非上游 LenoMusic v0.2.15.1 的 92c54dda：
#   92c54dda 落后 main 34 个提交，缺 dl_engine 必需的 setDownloadTimeouts（c1fba118）
#   和 ARM64 curl 回调修复（f20bf1d3）⇒ 上游 mac 构建当前是坏的；main 已全部含。
checkout_source src/LenoLang cheng8214/LenoLang 5106b8b4954b5c95ec552340d25e94c7ac5b4211
checkout_source src/port-reference jarodHAN/LenoMusic-macos 9105624dda75e26acd49d78bc677de1e75980a15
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
