#!/usr/bin/env bash
# 构建 maimai-native-runtime 的 Debian/Ubuntu 系统级安装包。
# 用法：bash packaging/deb-runtime/build-deb.sh
# 可选环境变量：VERSION（默认 0.1.0）、DIST_DIR、KEEP_STAGE。
#
# 只装可合法分发的部分：C stub 动态库、Mono 兼容 stub、LinuxQrFix.dll、
# dxbc2spv、spirv-cross、配置模板与安装脚本。Unity 私有运行库与游戏文件
# 不随包分发，由 install.sh 在用户本机从 Unity 官方 CDN 下载并打补丁。
set -euo pipefail

PACKAGING_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -P "$PACKAGING_DIR/../.." && pwd)"
VERSION="${VERSION:-0.1.0}"
PACKAGE_NAME="maimai-native-runtime"
DIST_DIR="${DIST_DIR:-$REPO_DIR/dist}"
ARCH="amd64"
PAYLOAD="$REPO_DIR/packaging/arch-runtime/maimai-native-runtime-payload.tar.zst"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/maimai-native-runtime-deb.XXXXXX")"
ROOT="$STAGE_DIR/root"
DEBIAN="$ROOT/DEBIAN"

cleanup() {
    if [ "${KEEP_STAGE:-0}" = "1" ]; then
        echo "保留临时构建目录：$STAGE_DIR" >&2
    else
        rm -rf -- "$STAGE_DIR"
    fi
}
trap cleanup EXIT

die() {
    echo "构建失败：$*" >&2
    exit 1
}

require_tool() {
    command -v "$1" >/dev/null 2>&1 || die "缺少工具 $1"
}

for tool in bash tar zstd dpkg-deb fakeroot sha256sum find install; do
    require_tool "$tool"
done

if ! [[ "$VERSION" =~ ^[0-9][A-Za-z0-9.+:~-]*$ ]]; then
    die "版本号不合法：$VERSION"
fi

[ -f "$PAYLOAD" ] || die "缺少运行时 payload：$PAYLOAD"

# 解包 payload。
tar --zstd -xf "$PAYLOAD" -C "$STAGE_DIR"
PAYLOAD_ROOT="$STAGE_DIR/maimai-native-runtime"
[ -d "$PAYLOAD_ROOT" ] || die "payload 解包后缺少 maimai-native-runtime 目录"

for f in \
    install.sh \
    scripts/run_game.sh \
    mods/LinuxQrFix.dll \
    build/dxbc2spv \
    build/spirv-cross \
    lib/plugins/libPreLoad.so \
    lib/plugins/libCake.so \
    lib/mono/libgdiplus.so \
    tools/fetch_unity_linux_support.py \
    tools/patch_linux_player.py; do
    [ -f "$PAYLOAD_ROOT/$f" ] || die "payload 缺少文件：$f"
done

# 明确断言 Unity 私有文件与游戏数据不在包内。
if [ -e "$PAYLOAD_ROOT/bin/Sinmai.x86_64" ]; then
    die "payload 包含 Unity 私有文件 bin/Sinmai.x86_64"
fi
if [ -d "$PAYLOAD_ROOT/lib/unity" ]; then
    die "payload 包含 Unity 私有运行库 lib/unity"
fi

APP_ROOT="$ROOT/usr/lib/$PACKAGE_NAME"
mkdir -p "$APP_ROOT" "$ROOT/usr/bin" \
    "$ROOT/usr/share/maimai-native-runtime" \
    "$ROOT/usr/share/doc/$PACKAGE_NAME" "$DEBIAN"

cp -a "$PAYLOAD_ROOT/." "$APP_ROOT/"

# 权限：目录 0755、文件 0644，可执行文件与 .so 保持 0755。
find "$APP_ROOT" -type d -exec chmod 0755 {} +
find "$APP_ROOT" -type f -exec chmod 0644 {} +
chmod 0755 "$APP_ROOT/install.sh" "$APP_ROOT/scripts/run_game.sh"
chmod 0755 "$APP_ROOT/build/dxbc2spv" "$APP_ROOT/build/spirv-cross"
find "$APP_ROOT/lib" -name '*.so' -exec chmod 0755 {} +
find "$APP_ROOT/tools" -name '*.py' -exec chmod 0755 {} +

# udev 规则：不自动启用，用户自行复制安装。
install -m 0644 "$APP_ROOT/config/udev/99-maimai-controller.rules" \
    "$ROOT/usr/share/maimai-native-runtime/99-maimai-controller.rules"

install -m 0644 "$APP_ROOT/LICENSE" "$ROOT/usr/share/doc/$PACKAGE_NAME/LICENSE"
install -m 0644 "$APP_ROOT/NOTICE" "$ROOT/usr/share/doc/$PACKAGE_NAME/NOTICE"

# 生成 DEBIAN/control。
CONTROL="$DEBIAN/control"
size_kb="$(du -sk "$ROOT/usr" | cut -f1)"
cat > "$CONTROL" <<EOF
Package: $PACKAGE_NAME
Version: $VERSION
Architecture: $ARCH
Maintainer: maimai-launcher maintainers <maintainers@maimai-launcher.invalid>
Installed-Size: $size_kb
Depends: libc6
Section: games
Priority: optional
Homepage: https://github.com/clpsys/maimai-launcher
Description: maimai DX 的 Linux 原生运行层（不含 Unity 私有运行库）
 包含本项目自行编译的 C stub 动态库、Mono 兼容 stub、LinuxQrFix.dll、
 dxbc2spv、spirv-cross、配置模板与安装脚本，安装到
 /usr/lib/maimai-native-runtime。
 .
 不含 Unity 的 LinuxPlayer、Unity 运行库，也不含任何游戏数据；
 缺少时由 install.sh 或启动器从 Unity 官方 CDN 下载并打补丁。
EOF

# 生成 md5sums（dpkg 规范要求）。
(
    cd "$ROOT"
    find usr -type f -print0 | sort -z | xargs -0 md5sum > "$DEBIAN/md5sums"
)
chmod 0644 "$DEBIAN/md5sums"
chmod 0755 "$DEBIAN"

mkdir -p "$DIST_DIR"
DEB_NAME="${PACKAGE_NAME}_${VERSION}_${ARCH}.deb"
DEB_PATH="$DIST_DIR/$DEB_NAME"
TMP_DEB="$STAGE_DIR/$DEB_NAME"

SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1767028200}" fakeroot -- \
    dpkg-deb --root-owner-group --build "$ROOT" "$TMP_DEB" >/dev/null

mv "$TMP_DEB" "$DEB_PATH"
chmod 0644 "$DEB_PATH"
(cd "$DIST_DIR" && sha256sum "$DEB_NAME" > "$DEB_NAME.sha256")

echo "已生成：$DEB_PATH"
echo "校验：$DEB_PATH.sha256"
