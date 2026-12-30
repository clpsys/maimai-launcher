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
[[ $pkgver == 0.1.8 ]] || fail "pkgver=$pkgver"
[[ $pkgrel == 1 ]] || fail "pkgrel=$pkgrel"
[[ ${arch[*]} == any ]] || fail "arch=${arch[*]}"
[[ ${depends[*]} == "python-pyqt6 maimai-native-runtime" ]] || fail "depends=${depends[*]}"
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
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/resources/start.bat ]] || fail '缺少内置 start.bat'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/resources/run_game.sh ]] || fail '缺少内置 run_game.sh'
[[ $(stat -c '%a' "$pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/resources/run_game.sh") == 644 ]] \
  || fail '内置 run_game.sh 应作为资源安装为 644（启动时再赋予可执行权限）'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/locale/en/LC_MESSAGES/maimai-launcher.mo ]] \
  || fail '缺少 English 翻译资源'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/locale/zh_TW/LC_MESSAGES/maimai-launcher.mo ]] \
  || fail '缺少繁體中文翻译资源'
[[ -f $pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/locale/ja/LC_MESSAGES/maimai-launcher.mo ]] \
  || fail '缺少日本語翻译资源'
[[ -f $pkgdir/usr/share/applications/maimai-launcher.desktop ]] || fail '缺少桌面文件'
[[ -f $pkgdir/usr/share/icons/hicolor/scalable/apps/maimai-launcher.svg ]] || fail '缺少图标'
[[ -f $pkgdir/usr/share/licenses/maimai-launcher/LICENSE ]] || fail '缺少许可证'
! find "$pkgdir" -name '__pycache__' -o -name '*.pyc' | grep -q . || fail '残留 __pycache__/pyc'
! find "$pkgdir" -iname '*maimai-native-core*' | grep -q . || fail '不应包含核心包'
ok 'package() layout'

# 包内文件必须对普通用户可读：入口 0755，其余 0644，目录 0755。
[[ $(stat -c '%a' "$pkgdir/usr/lib/maimai-launcher/maimai-launcher") == 755 ]] \
  || fail '入口脚本权限应为 755'
[[ $(stat -c '%a' "$pkgdir/usr/lib/maimai-launcher/src/maimai_launcher/__init__.py") == 644 ]] \
  || fail '__init__.py 权限应为 644（否则普通用户启动报 PermissionError）'
[[ -z $(find "$pkgdir/usr/lib/maimai-launcher" -type f ! -perm 0644 ! -name 'maimai-launcher' -print -quit) ]] \
  || fail '包内仍有非 0644 可读权限的普通文件'
ok 'installed file modes'

# 回归：模拟源文件是 0600 时，package() 仍必须产出 0644。
cp -a "$srcdir" "$tmp/src-0600"
find "$tmp/src-0600" -type f -name '*.py' -exec chmod 0600 {} +
(
  set -e
  srcdir="$tmp/src-0600"
  pkgdir="$tmp/pkg-0600"
  mkdir -p "$pkgdir"
  source "$here/PKGBUILD"
  package >/dev/null
)
[[ $(stat -c '%a' "$tmp/pkg-0600/usr/lib/maimai-launcher/src/maimai_launcher/__init__.py") == 644 ]] \
  || fail '0600 源文件打包后仍不可读'
ok '0600 source permission regression'

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$pkgdir/usr/lib/maimai-launcher/src" \
  python3 -c 'import maimai_launcher, maimai_launcher.compat; print("import ok", maimai_launcher.__version__)' \
  || fail 'Python 包导入失败'
ok 'Python package import'
