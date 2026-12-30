#!/usr/bin/env bash
# 对已构建的 .deb 做解包后的导入/离屏启动验证。
set -euo pipefail

PACKAGING_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -P "$PACKAGING_DIR/../.." && pwd)"
VERSION="${VERSION:-0.1.8}"
DEB="${1:-$REPO_DIR/dist/maimai-launcher_${VERSION}_all.deb}"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/maimai-launcher-smoke.XXXXXX")"
trap 'rm -rf -- "$TMP"' EXIT

[ -f "$DEB" ] || { echo "找不到 deb：$DEB" >&2; exit 1; }
command -v dpkg-deb >/dev/null 2>&1 || { echo "缺少 dpkg-deb" >&2; exit 1; }

dpkg-deb -x "$DEB" "$TMP/root"
ENTRY="$TMP/root/usr/lib/maimai-launcher/maimai-launcher"
[ -x "$ENTRY" ] || { echo "解包后入口不可执行：$ENTRY" >&2; exit 1; }
RES="$TMP/root/usr/lib/maimai-launcher/src/maimai_launcher/resources"
[ -f "$RES/start.bat" ] || { echo "缺少内置 start.bat" >&2; exit 1; }
[ -f "$RES/run_game.sh" ] || { echo "缺少内置 run_game.sh" >&2; exit 1; }
LOCALE="$TMP/root/usr/lib/maimai-launcher/src/maimai_launcher/locale"
[ -f "$LOCALE/en/LC_MESSAGES/maimai-launcher.mo" ] || { echo "缺少 English 翻译资源" >&2; exit 1; }
[ -f "$LOCALE/zh_TW/LC_MESSAGES/maimai-launcher.mo" ] || { echo "缺少繁體中文翻译资源" >&2; exit 1; }
[ -f "$LOCALE/ja/LC_MESSAGES/maimai-launcher.mo" ] || { echo "缺少日本語翻译资源" >&2; exit 1; }

# 用解包出来的源码做导入检查，不依赖系统已安装的 maimai_launcher。
PYTHONPATH="$TMP/root/usr/lib/maimai-launcher/src" \
    python3 -c 'import maimai_launcher, maimai_launcher.compat, maimai_launcher.app; print("import ok:", maimai_launcher.__name__)'

# 解包入口在离屏模式下短启动，预期超时退出（GUI 事件循环）而非 ImportError/缺资源。
set +e
timeout --signal=TERM 6 env \
    QT_QPA_PLATFORM=offscreen \
    PYTHONPATH="$TMP/root/usr/lib/maimai-launcher/src" \
    "$ENTRY" >"$TMP/run.log" 2>&1
status=$?
set -e
echo "offscreen start exit=$status"
head -20 "$TMP/run.log" || true
if grep -Eq 'ImportError|ModuleNotFoundError|Traceback|缺少 PyQt6' "$TMP/run.log"; then
    echo "离屏启动日志出现导入错误" >&2
    exit 1
fi
if [ "$status" -ne 0 ] && [ "$status" -ne 124 ] && [ "$status" -ne 143 ]; then
    echo "离屏启动异常退出（status=$status）" >&2
    exit 1
fi
echo "smoke ok"
