#!/usr/bin/env bash
# 构建 maimai-launcher 的 Debian/Ubuntu 系统级安装包。
# 用法：bash packaging/deb/build-deb.sh
# 可选环境变量：VERSION（默认 0.1.4）、DIST_DIR、KEEP_STAGE。
set -euo pipefail

PACKAGING_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -P "$PACKAGING_DIR/../.." && pwd)"
VERSION="${VERSION:-0.1.4}"
PACKAGE_NAME="maimai-launcher"
DIST_DIR="${DIST_DIR:-$REPO_DIR/dist}"
ARCH="all"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/maimai-launcher-deb.XXXXXX")"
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

for tool in bash python3 dpkg-deb fakeroot sha256sum find install; do
    require_tool "$tool"
done

if ! [[ "$VERSION" =~ ^[0-9][A-Za-z0-9.+:~-]*$ ]]; then
    die "版本号不合法：$VERSION"
fi

for source_path in \
    "$REPO_DIR/maimai-launcher" \
    "$REPO_DIR/src/maimai_launcher" \
    "$REPO_DIR/assets/icon.svg" \
    "$REPO_DIR/src/maimai_launcher/resources/app-icon.svg" \
    "$PACKAGING_DIR/debian/control" \
    "$PACKAGING_DIR/debian/changelog" \
    "$PACKAGING_DIR/debian/copyright" \
    "$PACKAGING_DIR/debian/postinst" \
    "$PACKAGING_DIR/debian/postrm" \
    "$PACKAGING_DIR/templates/maimai-launcher.desktop"; do
    [ -e "$source_path" ] || die "缺少源文件或目录：$source_path"
done

if ! python3 -c 'import PyQt6.QtWidgets' >/dev/null 2>&1; then
    die "构建主机需要 PyQt6（构建脚本用它做导入自检）"
fi

APP_ROOT="$ROOT/usr/lib/$PACKAGE_NAME"
mkdir -p \
    "$APP_ROOT/src" \
    "$APP_ROOT/assets" \
    "$ROOT/usr/bin" \
    "$ROOT/usr/share/applications" \
    "$ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$ROOT/usr/share/doc/$PACKAGE_NAME" \
    "$DEBIAN"

# 启动器入口、源码与资源。
install -m 0755 "$REPO_DIR/maimai-launcher" "$APP_ROOT/maimai-launcher"
cp -R "$REPO_DIR/src/maimai_launcher" "$APP_ROOT/src/maimai_launcher"
cp -R "$REPO_DIR/assets/." "$APP_ROOT/assets/"
install -m 0644 "$REPO_DIR/assets/icon.svg" \
    "$ROOT/usr/share/icons/hicolor/scalable/apps/$PACKAGE_NAME.svg"

# 清理源码目录里的运行产物，避免把 __pycache__ 打进包。
find "$APP_ROOT" -type d -name __pycache__ -prune -exec rm -rf -- {} +
find "$APP_ROOT" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete

# 统一文件权限：源码可读，目录可进入，入口脚本可执行。
find "$APP_ROOT" -type d -exec chmod 0755 {} +
find "$APP_ROOT" -type f -exec chmod 0644 {} +
chmod 0755 "$APP_ROOT/maimai-launcher"

# /usr/bin 指向真正的入口脚本；入口会解析符号链接并把自身 src 加入 PYTHONPATH。
ln -s ../lib/$PACKAGE_NAME/maimai-launcher "$ROOT/usr/bin/$PACKAGE_NAME"

install -m 0644 "$PACKAGING_DIR/templates/maimai-launcher.desktop" \
    "$ROOT/usr/share/applications/$PACKAGE_NAME.desktop"
install -m 0644 "$PACKAGING_DIR/debian/copyright" \
    "$ROOT/usr/share/doc/$PACKAGE_NAME/copyright"
install -m 0644 "$REPO_DIR/LICENSE" \
    "$ROOT/usr/share/doc/$PACKAGE_NAME/LICENSE"
install -m 0644 "$PACKAGING_DIR/debian/changelog" \
    "$STAGE_DIR/changelog.Debian"
gzip -9n "$STAGE_DIR/changelog.Debian"
install -m 0644 "$STAGE_DIR/changelog.Debian.gz" \
    "$ROOT/usr/share/doc/$PACKAGE_NAME/changelog.Debian.gz"
cat > "$ROOT/usr/share/doc/$PACKAGE_NAME/README.Debian" <<'EOF'
maimai-launcher 的 Debian/Ubuntu 安装说明

启动器安装到 /usr/lib/maimai-launcher，菜单入口为 /usr/share/applications/maimai-launcher.desktop。

本包不包含 Unity 运行时、游戏文件或独立原生核心包 maimai-native-core。
原生模式需要另行部署核心包，并通过 compat.py 的候选路径或环境变量
MAIMAI_NATIVE_CORE 指定：

    export MAIMAI_NATIVE_CORE=/path/to/maimai-native-core

运行时依赖由系统提供：python3 (>= 3.10) 与 python3-pyqt6。
EOF

# 维护者脚本：刷新桌面数据库与图标缓存。
install -m 0755 "$PACKAGING_DIR/debian/postinst" "$DEBIAN/postinst"
install -m 0755 "$PACKAGING_DIR/debian/postrm" "$DEBIAN/postrm"

# 生成 DEBIAN/control：从 debian/control 的二进制段取字段，版本以本轮发布号为准。
CONTROL="$DEBIAN/control"
python3 - "$PACKAGING_DIR/debian/control" "$VERSION" "$ARCH" "$ROOT" "$CONTROL" <<'PY'
import sys
from pathlib import Path

source = Path(sys.argv[1]).read_text(encoding="utf-8")
version, arch, root, out = sys.argv[2], sys.argv[3], Path(sys.argv[4]), Path(sys.argv[5])

def parse(stanza):
    fields = {}
    key = None
    for line in stanza.splitlines():
        if line.startswith((" ", "\t")) and key:
            fields[key] += "\n" + line
        elif ":" in line:
            key = line.split(":", 1)[0]
            fields[key] = line
    return fields

stanzas = [parse(s) for s in source.strip().split("\n\n") if s.strip()]
source_fields = stanzas[0] if stanzas else {}
binary = None
for fields in stanzas:
    if fields.get("Package", "").strip() == "Package: maimai-launcher":
        binary = fields
        break
if binary is None:
    raise SystemExit("debian/control 里找不到 Package: maimai-launcher")

for inherited in ("Maintainer", "Section", "Priority", "Homepage", "Vcs-Browser", "Vcs-Git"):
    if inherited not in binary and inherited in source_fields:
        binary[inherited] = source_fields[inherited]
binary["Version"] = f"Version: {version}"
binary["Architecture"] = f"Architecture: {arch}"
size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
binary["Installed-Size"] = f"Installed-Size: {max(1, (size_kb + 1023) // 1024)}"

order = ["Package", "Version", "Architecture", "Maintainer", "Installed-Size",
         "Depends", "Section", "Priority", "Homepage", "Description"]
lines = []
for key in order:
    if key in binary:
        lines.append(binary.pop(key))
for key in list(binary):
        if key not in order:
            lines.append(binary[key])
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY

if ! grep -q '^Description:' "$CONTROL"; then
    die "control 缺少 Description 字段"
fi
if ! grep -q '^Depends:.*python3-pyqt6' "$CONTROL"; then
    die "control 缺少 python3-pyqt6 依赖"
fi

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

# 固定时间戳，便于重复构建得到可比较的产物。
SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1767028200}" fakeroot -- \
    dpkg-deb --root-owner-group --build "$ROOT" "$TMP_DEB" >/dev/null

mv "$TMP_DEB" "$DEB_PATH"
chmod 0644 "$DEB_PATH"
(cd "$DIST_DIR" && sha256sum "$DEB_NAME" > "$DEB_NAME.sha256")

echo "已生成：$DEB_PATH"
echo "校验：$DEB_PATH.sha256"
