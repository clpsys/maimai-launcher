#!/usr/bin/env bash
# 为 release 源码归档生成 PKGBUILD 用的 source/sha256sums 片段。
# 用法：./update-sums.sh /path/to/maimai-launcher-0.1.8.tar.zst [URL]
set -euo pipefail

if (($# < 1)); then
    printf '用法：%s <源码归档路径> [下载 URL]\n' "${0##*/}" >&2
    exit 2
fi

archive=$1
url=${2:-}
if [[ ! -f $archive ]]; then
    printf '找不到归档：%s\n' "$archive" >&2
    exit 1
fi

name=$(basename "$archive")
if [[ -z $url ]]; then
    url="https://github.com/clpsys/maimai-launcher/releases/download/v0.1.8/${name}"
fi

sum=$(sha256sum "$archive" | awk '{print $1}')
desktop_sum=$(cd "$(dirname "$0")" && sha256sum maimai-launcher.desktop | awk '{print $1}')
printf '# 以下两行覆盖 PKGBUILD 的 source/sha256sums（归档 = %s）\n' "$name"
printf 'source=("%s" "maimai-launcher.desktop")\n' "$url"
printf "sha256sums=('$sum' '$desktop_sum')\n"
printf '\n# 或不改 PKGBUILD，打包时导出：\n'
printf 'export MAIMAI_LAUNCHER_SOURCE_URL=%q\n' "$url"
printf 'export MAIMAI_LAUNCHER_SOURCE_SHA256=%s\n' "$sum"
