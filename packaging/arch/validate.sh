#!/usr/bin/env bash
# 在没有 makepkg 的机器上对 PKGBUILD 做静态检查，并在临时 $pkgdir 中模拟 package()。
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
ok() { printf 'ok: %s\n' "$*"; }

bash -n "$here/PKGBUILD" || fail 'bash -n PKGBUILD'
ok 'bash -n PKGBUILD'

# 读取 PKGBUILD 的顶层字段（不 source 其中的 makepkg 专用函数逻辑）。
eval "$(bash -c '
  set -e
  makepkg() { :; }
  source "$1"
  declare -p pkgname pkgver pkgrel arch depends makedepends license url source sha256sums
' _ "$here/PKGBUILD")"
[[ $pkgname == maimai-launcher ]] || fail "pkgname=$pkgname"
[[ $pkgver == 0.1.2 ]] || fail "pkgver=$pkgver"
[[ $pkgrel == 1 ]] || fail "pkgrel=$pkgrel"
[[ ${arch[*]} == any ]] || fail "arch=${arch[*]}"
[[ ${depends[*]} == python-pyqt6 ]] || fail "depends=${depends[*]}"
[[ ${source[0]} == "git+https://github.com/clpsys/maimai-launcher.git#tag=v${pkgver}" ]] || fail "source[0]=${source[0]}"
[[ ${source[1]} == maimai-launcher.desktop ]] || fail "source[1]=${source[1]}"
[[ ${sha256sums[0]} == SKIP ]] || fail "sha256sums[0]=${sha256sums[0]}"
[[ $(sha256sum "$here/maimai-launcher.desktop" | awk '{print $1}') == "${sha256sums[1]}" ]] \
  || fail 'maimai-launcher.desktop sha256 与 PKGBUILD 不一致'
ok 'PKGBUILD fields and desktop sha256'

desktop-file-validate "$here/maimai-launcher.desktop" || fail 'desktop-file-validate'
ok 'desktop-file-validate'

# 模拟 makepkg：把仓库根作为 git 源解包目录，桌面文件复制进 $srcdir。
srcdir="$tmp/src"
pkgdir="$tmp/pkg"
mkdir -p "$srcdir" "$pkgdir"
cp -a "$repo/." "$srcdir/"
cp "$here/maimai-launcher.desktop" "$srcdir/maimai-launcher.desktop"

(
  set -e
  # package() 需要的 makepkg 变量与函数。
  if [[ ! -f $srcdir/maimai-launcher ]]; then
    cp -a "$repo/maimai-launcher" "$srcdir/maimai-launcher"
  fi
  source "$here/PKGBUILD"
  package >/dev/null
)

[[ -L $pkgdir/usr/bin/maimai-launcher ]] || fail '缺少 /usr/bin/maimai-launcher 符号链接'
[[ $(readlink "$pkgdir/usr/bin/maimai-launcher") == ../lib/maimai-launcher/maimai-launcher ]] \
  || fail '符号链接目标不正确'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/__init__.py ]] || fail '缺少 Python 包'
[[ -f $pkgdir/usr/lib/maimai-launcher/assets/icon.svg ]] || fail '缺少 assets/icon.svg'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/resources/app-icon.svg ]] || fail '缺少包内图标'
[[ -f $pkgdir/usr/share/applications/maimai-launcher.desktop ]] || fail '缺少桌面文件'
[[ -f $pkgdir/usr/share/icons/hicolor/scalable/apps/maimai-launcher.svg ]] || fail '缺少图标'
[[ -f $pkgdir/usr/share/licenses/maimai-launcher/LICENSE ]] || fail '缺少许可证'
! find "$pkgdir" -name '__pycache__' -o -name '*.pyc' | grep -q . || fail '残留 __pycache__/pyc'
! find "$pkgdir" -iname '*maimai-native-core*' | grep -q . || fail '不应包含核心包'
ok 'package() layout'

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$pkgdir/usr/lib/maimai-launcher/src" \
  python3 -c 'import maimai_launcher, maimai_launcher.compat; print("import ok", maimai_launcher.__version__)' \
  || fail 'Python 包导入失败'
ok 'Python package import'
