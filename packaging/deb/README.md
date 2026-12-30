# Debian / Ubuntu 打包

`build-deb.sh` 从本仓库的 `src/`、`assets/` 与入口脚本组装系统级安装包，产物输出到
仓库根目录的 `dist/`。脚本只依赖 `bash`、`dpkg-deb`、`fakeroot`、`sha256sum` 与
`python3`，不要求安装 debhelper。

## 构建

```bash
bash packaging/deb/build-deb.sh
# 可选：指定版本
VERSION=0.1.8 bash packaging/deb/build-deb.sh
```

产物：

```text
dist/maimai-launcher_0.1.8_all.deb
dist/maimai-launcher_0.1.8_all.deb.sha256
```

## 依赖

`Depends` 里除 `python3` 与 `python3-pyqt6` 外还有 `maimai-native-runtime`，
即原生运行层（见 `../deb-runtime/`）。装启动器时一并装它，启动器才能自动找到
`/usr/lib/maimai-native-runtime/`。

## 安装内容

```text
/usr/lib/maimai-launcher/             启动器源码、入口脚本、assets 与包内资源
/usr/bin/maimai-launcher -> ../lib/maimai-launcher/maimai-launcher
/usr/share/applications/maimai-launcher.desktop
/usr/share/icons/hicolor/scalable/apps/maimai-launcher.svg
```

安装包只依赖 `python3 (>= 3.10)` 与 `python3-pyqt6`。原生核心包
`maimai-native-core`、Unity 运行时和游戏文件不打入 deb；启动器会按
`compat.py` 的候选路径查找核心包，也可以用 `MAIMAI_NATIVE_CORE` 指定。

## 手工检查

```bash
dpkg-deb --info dist/maimai-launcher_0.1.8_all.deb
dpkg-deb --contents dist/maimai-launcher_0.1.8_all.deb
desktop-file-validate packaging/deb/templates/maimai-launcher.desktop
bash -n packaging/deb/build-deb.sh
```

安装（需要 root）：

```bash
sudo apt install ./dist/maimai-launcher_0.1.8_all.deb
maimai-launcher
```
