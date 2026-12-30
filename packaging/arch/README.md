# Arch Linux 打包

`PKGBUILD` 只安装启动器本身（GUI、入口脚本、桌面文件与图标）。它不包含
Unity 运行时或任何游戏数据。原生运行层由 `depends` 里的
`maimai-native-runtime` 提供（见 `../arch-runtime/`）；启动器会按 `compat.py`
的候选路径自动找到它，也可以用 `MAIMAI_NATIVE_RUNTIME=/path/to/maimai-native-runtime`
指定，或保留旧的 `maimai-native-core` 源码树方式（`MAIMAI_NATIVE_CORE=...`）。

首次启动时如果缺少 Unity 运行库，启动器会弹窗确认，从 Unity 官方 CDN 下载
约 264 MB 的 Linux Playback Support，并在本机给 `LinuxPlayer` 打补丁、部署到
游戏目录。

## 构建

需要 Arch Linux 的 `base-devel`（`makepkg`、`git` 等）与 `python-pyqt6`：

```bash
sudo pacman -S --needed base-devel python-pyqt6
cd packaging/arch
makepkg -si
```

生成的包名为 `maimai-launcher-0.1.8-1-any.pkg.tar.zst`（包内版本来自 `pkgver`，
与启动器代码里的 `__version__` 是否同步取决于上游发布时是否更新该字段）。

也可以只构建、不安装：

```bash
makepkg
```

构建完成后用 `namcap` 检查依赖与文件权限（需安装 `namcap`）：

```bash
namcap maimai-launcher-0.1.8-1-any.pkg.tar.zst
```

## 源码来源与 checksum

默认使用 git 源，避免在 release 归档发布或重新打包前写死校验值：

```bash
source=("git+https://github.com/clpsys/maimai-launcher.git#tag=v${pkgver}")
```

桌面文件 `maimai-launcher.desktop` 是与 `PKGBUILD` 同目录的本地 `source` 文件，
其 sha256 一并写入 `sha256sums`：

```bash
source=("git+https://github.com/clpsys/maimai-launcher.git#tag=v${pkgver}" "maimai-launcher.desktop")
sha256sums=('SKIP' '<桌面文件的 sha256>')
```

这要求仓库已经推送 `v0.1.8` tag（本轮发布已创建 v0.1.8）。若 tag 尚未推送，先推送 tag，
或者在打包前修改 `pkgver`/`source` 指向已存在的标签。git 以完整 clone 方式由 makepkg
管理，`sha256sums=('SKIP')` 是 git 源的正常写法。

如需改用固定源码归档（例如 release 提供的
`maimai-launcher-0.1.8.tar.zst` 或 `tar.gz`），在运行 `makepkg` 时导出：

```bash
export MAIMAI_LAUNCHER_SOURCE_URL="https://github.com/clpsys/maimai-launcher/releases/download/v0.1.8/maimai-launcher-0.1.8.tar.zst"
export MAIMAI_LAUNCHER_SOURCE_SHA256="$(sha256sum /path/to/maimai-launcher-0.1.8.tar.zst | awk '{print $1}')"
makepkg -si
```

`PKGBUILD` 会改用该 URL 并把实测 sha256 写入 `sha256sums`；sha256 为空时会报错退出，
不会静默放过。也可以使用 `update-sums.sh` 生成可直接粘贴的 `source`/`sha256sums`
片段：

```bash
./update-sums.sh /path/to/maimai-launcher-0.1.8.tar.zst
```

归档解包目录会被自动识别：既支持旧仓库根的 `maimai-launcher/` + `maimai-native-core/`
嵌套布局，也支持只含启动器的 `maimai-launcher-0.1.8/` 或直接把启动器文件放在归档
根下的布局。最终以发布归档实际内容为准。

`.SRCINFO` 是手工维护的，**未经 makepkg 验证**；修改 `PKGBUILD` 后应重新生成：

```bash
makepkg --printsrcinfo > .SRCINFO
```

## 安装内容

```text
/usr/lib/maimai-launcher/maimai-launcher          仓库入口脚本（按自身位置寻找 src/）
/usr/lib/maimai-launcher/src/maimai_launcher/      Python 包与 resources/*.svg
/usr/lib/maimai-launcher/assets/                   assets/icon.svg
/usr/bin/maimai-launcher -> /usr/lib/maimai-launcher/maimai-launcher
/usr/share/applications/maimai-launcher.desktop    使用 /usr/bin 入口与图标主题
/usr/share/icons/hicolor/scalable/apps/maimai-launcher.svg
```

`maimai-launcher.desktop` 已在本地 `source` 中列出并带 sha256，修改该文件后需用
`./update-sums.sh` 重新生成桌面文件校验值或手动更新 `_desktop_sha256`。

## 本机（Ubuntu）静态验证

本机没有 `makepkg`/`namcap`，只能做静态和安装布局验证：

```bash
bash -n PKGBUILD
bash validate.sh                 # 字段检查、桌面文件校验与临时目录安装模拟
desktop-file-validate maimai-launcher.desktop
```

`validate.sh` 用 `PKGBUILD` 的 `package()` 函数在临时 `$pkgdir` 中执行安装布局
模拟（不替换系统目录），然后检查 `/usr/bin/maimai-launcher`、桌面文件、图标和
Python 包资源是否齐全。

## 运行依赖

- `python-pyqt6`（Arch 官方仓库包名）
- `git`（仅 makedepends，用于签出源码）
- 运行时不需要核心包；缺少 `maimai-native-core` 时启动器仍可打开界面并提示用户
  配置，相关检查和运行依赖由用户另行安装。
