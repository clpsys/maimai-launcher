#!/usr/bin/env bash
# 安装舞萌启动器到当前用户的应用菜单（无需 root）。
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/maimai-launcher"
APPLICATIONS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$APPLICATIONS_DIR/maimai-launcher.desktop"

command -v python3 >/dev/null 2>&1 || { echo "需要 python3" >&2; exit 1; }
if ! python3 -c 'import PyQt6.QtWidgets' >/dev/null 2>&1; then
    echo "需要 PyQt6：apt 安装 python3-pyqt6，dnf 安装 python3-qt6。" >&2
    exit 1
fi

mkdir -p "$INSTALL_DIR" "$APPLICATIONS_DIR"
rm -rf "$INSTALL_DIR/src" "$INSTALL_DIR/assets"
cp -R "$APP_DIR/src" "$INSTALL_DIR/src"
cp -R "$APP_DIR/assets" "$INSTALL_DIR/assets"
cp "$APP_DIR/maimai-launcher" "$INSTALL_DIR/maimai-launcher"
chmod +x "$INSTALL_DIR/maimai-launcher"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=舞萌启动器
Name[zh_TW]=maimai 啟動器
Name[ja]=maimai でらっくす ランチャー
Name[en]=maimai Launcher
Comment=管理 Wine/Proton 与 Linux 原生 Unity 的舞萌启动方式
Exec="$INSTALL_DIR/maimai-launcher" %U
Icon=$INSTALL_DIR/assets/icon.svg
Terminal=false
Categories=Game;
Keywords=maimai;舞萌;Proton;Wine;Unity;
StartupNotify=true
StartupWMClass=maimai-launcher
EOF
chmod +x "$DESKTOP_FILE"
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
fi

echo "已安装到：$INSTALL_DIR"
echo "应用菜单入口：$DESKTOP_FILE"
echo "直接运行：$INSTALL_DIR/maimai-launcher"
