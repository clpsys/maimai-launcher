# 舞萌启动器

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md)

项目主页：<https://github.com/clpsys/maimai-launcher>

> 本项目是第三方开源工具，与 SEGA、maimai DX 及其运营方没有任何关联，也未获其授权或认可。游戏及相关素材的权利归各自权利人所有。

面向 *maimai DX*（`Sinmai`）的完整 Linux 启动器套件：界面、路径检测、Proton/Wine/Linux 原生三种启动方式、服务器与卡号配置都在这一套里。原生运行组件、插件和 Unity 补丁脚本属于独立项目 [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native)；两个仓库各自维护、各自发布，启动器不会复制一份核心源码到自己的仓库。

- **Proton**：通过 Steam 兼容层运行 Windows 版，支持 `Proton Experimental`（推荐）、`Proton 11.0`、`Proton 10.0`，以及其它 Proton 与 GE-Proton；自动设置 Steam Compat 路径、AppID 与兼容前缀，自动修复 `Y:` 盘映射。优先使用游戏目录里的 `start.bat`，缺失时自动写入启动器内置版本。
- **Wine**：通过独立 Wine 前缀运行 Windows 版，不经过 Steam。
- **Linux 原生**：运行独立核心包 `maimai-native-core/` 部署出的原生 Unity 运行时。

启动器内置通用的 `start.bat` 和 `run_game.sh`：游戏目录缺少对应脚本时会在启动前自动补写，已有脚本不会被覆盖。

启动器本身不分发 Unity、MelonLoader 或游戏文件。

许可证：GPL-3.0-or-later，见 [LICENSE](LICENSE)。

## 目录结构

```text
maimai-launcher/        # 本仓库：完整启动器套件：GUI、配置、三种启动路径、打包脚本
maimai-native-core/     # 独立核心仓库 clpsys/sinmai-linux-native 的本地目录（不在本仓库内）
```

核心包需要另外从 [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native) 获取，放在 `maimai-launcher/` 的同级目录 `maimai-native-core/`，或放到 `~/.local/share/maimai-launcher/maimai-native-core`，或用环境变量 `MAIMAI_NATIVE_CORE=/path/to/core` 指定。找不到核心包时，启动器仍可使用 Proton/Wine 模式，Linux 原生模式会提示缺少核心包的位置。

## 快速开始

需要 Linux x86_64、Python 3.10+ 和 PyQt6：

```bash
# Ubuntu / Debian
sudo apt install python3-pyqt6
# Fedora
sudo dnf install python3-qt6
```

直接运行：

```bash
./maimai-launcher
```

安装到应用菜单（用户级，无需 root）：

```bash
./install.sh
```

### Debian / Ubuntu 安装包

```bash
bash packaging/deb/build-deb.sh
sudo apt install ./dist/maimai-launcher_0.1.7_all.deb
```

或直接 `sudo dpkg -i dist/maimai-launcher_0.1.7_all.deb` 后补装依赖。deb 会把启动器装到
`/usr/lib/maimai-launcher/`、`/usr/bin/maimai-launcher`、桌面菜单与图标目录；见
[packaging/deb/README.md](packaging/deb/README.md)。

### Arch Linux（PKGBUILD）

```bash
cd packaging/arch-runtime
makepkg -si
cd ../arch
makepkg -si
```

先装 `maimai-native-runtime`（原生运行层，`arch=(x86_64)`），再装 `maimai-launcher`。
启动器包已把运行层列进 `depends`，用 `pacman -U` 或从 AUR 安装都会一起拉取。
运行层里只放本项目自行编译的 C stub、Mono stub、`LinuxQrFix.dll`、`dxbc2spv`、
`spirv-cross`、配置模板和脚本；Unity 私有运行库与游戏文件不随包分发。

PKGBUILD 依赖 Arch 官方仓库的 `python-pyqt6`；默认源码为仓库的 `v0.1.8` tag，也支持通过
`MAIMAI_LAUNCHER_SOURCE_URL` / `MAIMAI_LAUNCHER_SOURCE_SHA256` 改用发布归档。详见
[packaging/arch/README.md](packaging/arch/README.md)。

首次启动会自动扫描游戏目录、Steam、Proton 和原生 Package 目录；也可以在界面里选择，或手动编辑。

## 缺失组件与下载

### Proton 兼容性与推荐版本

当前本机实测并通过 `start.bat` 完整启动流程的 Proton 有三个：

- **Proton Experimental**（`experimental-11.0-20261221-x86_64`）：推荐版本，使用正常 `start.bat` 流程验证通过。
- **Proton 11.0**（`proton-11.0-3-x86_64`）：在隔离前缀中验证通过。
- **Proton 10.0**（`proton-10.0-4b`）：在原工作前缀的副本上会中途退出（退出码 128）；在全新前缀并补齐与主前缀相同的 VC++ 运行库后可以加载游戏，但完整的 `start.bat + AMDaemon` 流程尚未确认，暂不建议作为默认版本。

`Proton 9.0 (Beta)`、`Proton Hotfix` 以及 SteamLibrary 中的另一份 `Proton - Experimental` 只有约 25–33 KB，缺少 `proton` 脚本，属于不完整安装，未纳入兼容性验证。启动器同时接受其他 Proton 版本和 GE-Proton，并自动读取实际版本号；非推荐系列会提示未列入验证范围，但不会被阻止。

- 在 Steam 库中搜索 `Proton Experimental` 并安装；安装后脚本通常位于 `~/.local/share/Steam/steamapps/common/Proton - Experimental/proton`。
- Steam 页面：<https://store.steampowered.com/app/1493710/Proton_Experimental/>
- Proton 项目主页：<https://github.com/ValveSoftware/Proton>

启动器的 Proton 页面会显示读取到的实际版本，检测到 Experimental 系列时标记为推荐版本。Proton 页面还会列出工作方式：自动设置 Steam Compat 路径、AppID 与兼容前缀，自动修复 `Y:` 盘映射，自动切换 Windows 着色器与 Linux 适配库，并在缺少 `start.bat` 时写入内置版本。

### 没有原生 Unity 时

安装了 `maimai-native-runtime` 运行时包（Arch）之后，启动器会自动检测系统里的
运行层。缺少 Unity 运行库时，点击“下载 Unity Linux Support”（或直接点启动）
会弹窗确认，然后从 Unity 官方 CDN 下载约 264 MB 的支持包、在本机给
`LinuxPlayer` 打补丁并部署到游戏目录，完成后再继续启动。

Unity 的 LinuxPlayer 与运行库属于 Unity Technologies 的私有版权物，本项目
不随包分发，只提供官方下载地址与自动补丁流程。

原生模式需要 **Unity 2018.4.7f1 Linux Playback Support**（changeset `b9a993fd1334`，官方 pkg 约 264 MB）：

```text
https://download.unity3d.com/download_unity/b9a993fd1334/MacEditorTargetInstaller/UnitySetup-Linux-Support-for-Editor-2018.4.7f1.pkg
```

也可以查看 Unity 编辑器归档页：<https://unity.com/releases/editor/archive>。从独立核心仓库获取核心源码后，用核心包安装（会自动把 `LinuxPlayer` 修补为 `Sinmai.x86_64` 并部署 Mono/Unity 运行库）：

```bash
git clone https://github.com/clpsys/sinmai-linux-native.git maimai-native-core
cd maimai-native-core
bash scripts/install.sh --download-unity --patch-shaders /path/to/Package
```

也可以让核心包脚本从 Unity 官方 CDN 下载并校验（MD5 `a936a7bdc463b424ec8042fd8a24fadf`）：

```bash
python3 tools/fetch_unity_linux_support.py
```

启动器的 Linux 原生页面会检测 `Sinmai.x86_64` 与 Unity 运行库；缺失时会显示官方下载链接，并给出到核心包定位的入口。

## 三种启动方式

### Linux 原生（使用 `maimai-native-core`）

原生核心包 `maimai-native-core/` 由独立项目 [`clpsys/sinmai-linux-native`](https://github.com/clpsys/sinmai-linux-native) 维护，在本仓库之外单独发布。其 [README](https://github.com/clpsys/sinmai-linux-native) 与 [`scripts/run_game.sh`](https://github.com/clpsys/sinmai-linux-native/blob/master/scripts/run_game.sh) 定义了原生运行方式，本启动器与核心包按它实现：

配置项：`原生游戏目录`、可选的 `额外启动参数` 与“优先使用 `run_game.sh`”。

默认执行原生游戏目录内的 `run_game.sh`；脚本不存在时，启动前会写入启动器内置版本（已有脚本不覆盖）。关闭“优先使用 run_game.sh”开关时，按该仓库的约定直接执行：

```text
Sinmai.x86_64 -force-glcore -screen-fullscreen 0 -screen-width 1080 -screen-height 1920 \
  --melonloader.disablestartscreen
```

并设置：

- `MONO_PATH`：`Sinmai_Data/Managed`、`MelonLoader/net35`、`MelonLoader/Dependencies/SupportModules`、`MelonLoader/Managed`、`Mods`
- `LD_LIBRARY_PATH`：`Sinmai_Data/Mono/x86_64`、`Sinmai_Data/MonoBleedingEdge/x86_64`、`Sinmai_Data/Plugins/x86_64`
- 存在 `Sinmai_Data/Plugins/x86_64/libv4l2_filter.so` 时设置 `LD_PRELOAD`

额外参数按 `shlex` 规则拆分成参数列表；例如 `--music 8 --difficulty 3 --autoplay None`。

该仓库提供的原生能力（由运行层本身实现，启动器只负责调用）：

- 原生 Linux Unity 启动与 GLCore Shader 转译
- PowerOn 网络认证与超时重试
- Cake HTTP 加密与端点适配
- Aime 长按 Enter 刷卡模拟
- 小键盘热键：`Keypad5` 切换 AutoPlay、`Keypad4/6` 前后跳转、`KeypadEnter` 暂停/继续
- `.sh` 启动器彩色分级日志与 `MAIMAI_LOG_FILE`

如果只需要图形界面，启动器默认走 `run_game.sh`，会沿用上述脚本行为；界面会把 `MAIMAI_NO_COLOR=1` 传给脚本，避免日志里混入终端颜色控制码。

内置脚本的行为约定：

- 附加参数会原样透传给游戏（例如 `--music 8 --difficulty 3`），启动器不会吞掉或改写。
- 脚本以游戏的退出码结束；`run_game.sh` 取管道中 `Sinmai.x86_64` 的状态，不会因为 `tee` 成功而把崩溃报成 0。
- `start.bat` 会先等待 `amdaemon.exe` 启动就绪，再拉起 `Sinmai.exe`，避免竞态导致的启动失败。
- 屏幕参数默认 `-screen-fullscreen 0 -screen-width 1080 -screen-height 1920`，可用环境变量 `MAIMAI_SCREEN_ARGS` 覆盖。

原生模式首次转译 Shader 需要核心包内的 `build/dxbc2spv`。启动器发现该工具缺失时，会自动在核心包目录执行 `make tools`（需要 `make` 和 `libvkd3d-shader` 开发头文件）；构建失败会显示 `make` 的输出。也可以手动执行：

```bash
cd maimai-native-core
make tools
```

### 网络与卡号

启动器侧栏的“网络与卡号”页面会读写当前游戏目录（Windows 兼容层为 `<游戏目录>/Package`，原生为 `<原生游戏目录>`）中的三份配置：

- `net_config.ini`：服务器地址、协议（`auto` / `lite` / `poweron`）、`keychip_id`、`board_id`、`game_id`、`title_ver`，以及保留的 `region_code`、`ssl_verify`、`timeout_sec`
- `DEVICE/aime.txt`：20 位十六进制 Aime 卡号（10 字节）；如果 `segatools.ini` 了 `[AIME] aimePath`，会写入它指向的文件
- `segatools.ini`：`[DNS] AimeDB` 与 `[AIME] AimeDBPort`，默认 `aime.mumur.net:22345`

常用操作：

- 服务器预设：`Mumur · play.mumur.net`、`国服 Lite · at.sys-allnet.cn`，也可以直接输入自定义域名、IP:端口或完整 URL
- “测试服务器”只做 TCP 连通性测试，不代替游戏内 ALL.NET 认证
- 主配置页右下角的“快捷填卡号”会直接跳转到卡号输入框；支持“从剪贴板粘贴”和“从当前文件读取”
- 修改在下次启动游戏时生效；切换启动方式或页面时会自动保存，校验失败会停留在当前页并显示原因
- 写入采用原子替换，并保留 `net_config.ini` / `segatools.ini` 中已有的注释和未知键

### Proton

配置项：`游戏目录`、`Steam 目录`、`Proton 脚本`、`Compat 前缀`。

支持范围：

启动确认：Proton/Wine 启动前会检查当前前缀是否缺少 VC++ 2012 运行库（`msvcr110.dll`、`msvcp110.dll`、`vcomp110.dll`）。缺失时会弹窗说明下载地址和安装位置，用户手动确认后才会从微软官方下载安装包、校验 SHA256，并静默安装到当前前缀；安装完成后自动继续启动，选择取消则不会启动。

实测结果（本机）：

- **Proton Experimental 11.0**：推荐版本，`start.bat` 完整流程验证通过；启动器会自动读取 `version` 文件并显示实际版本。
- **Proton 11.0**：隔离前缀验证通过。
- **Proton 10.0**：原工作前缀副本上中途退出；全新前缀补齐 VC++ 运行库后可以加载，但完整 `start.bat + AMDaemon` 流程未确认，暂不建议作为默认版本。
- **其他 Proton 与 GE-Proton**：可以尝试，启动器按同一套 Steam Compat 环境变量运行，并提示未列入推荐验证范围。
- `Proton 9.0 (Beta)`、`Proton Hotfix` 及 SteamLibrary 中的另一份 Experimental 目录缺少 `proton` 脚本，属于不完整安装，未测试。

#### 粉屏修复：原生/Windows 着色器自动切换

原生模式会把 `Sinmai_Data` 里的 Unity 着色器资产原地改成 Linux GLSL，并留下
`.maimai-native-shaders-patched` 标记与 `.orig` 原始备份。Proton/Wine 走 D3D11，
不能读取这些 GLSL 资产，否则会显示粉屏。启动器会在每次启动时自动切换：

- **启动 Proton 或 Wine**：如果检测到原生 Shader 标记，从 `.orig` 还原
  `unity_builtin_extra`、`unity default resources`、`globalgamemanagers.assets`、
  `resources.assets`，移除标记，并停用 `LinuxQrFix.dll`、恢复 `AdxHidIoMod.dll`。
- **启动 Linux 原生**：如果当前是 Windows 原始着色器，调用核心包的
  `tools/patch_game.py` 重新转译，写入标记，并切回 `LinuxQrFix.dll`。

因此同一个游戏目录可以在 Proton/Wine 和原生模式之间来回切换。原始 `.orig`
备份始终保留；没有 `.orig` 时，如果再次需要转译会提示先恢复游戏文件。
如果手工切换资产导致状态不一致，启动前准备阶段会修正或给出明确错误。

启动时会：

1. 确认 `Package/Sinmai.exe` 与 Proton 脚本存在；`start.bat` 缺失时写入启动器内置版本。
2. 将 `pfx/dosdevices/y:` 指向 `<游戏目录>/Package`（可通过选项关闭）。
3. 设置 `STEAM_COMPAT_CLIENT_INSTALL_PATH`、`STEAM_COMPAT_DATA_PATH`、`STEAM_COMPAT_APP_ID`。
4. 设置与既有桌面脚本一致的 `WINEDLLOVERRIDES`、`WINEDEBUG`、`OPENSSL_ia32cap`。
5. 执行 `proton run cmd.exe /c start.bat`。

### Wine

配置项：`游戏目录`、`Wine 可执行文件`、`Wine 前缀`。启动时设置 `WINEPREFIX` 与相同的 DLL override，执行 `wine cmd.exe /c start.bat`（`start.bat` 缺失时写入启动器内置版本），同样支持修复 `Y:` 映射。

## 界面操作

- 侧边栏切换 `Proton` / `Wine` / `Linux 原生`，以及 `启动配置` / `运行日志` / `网络与卡号`。
- 侧边栏的“语言”可选 **简体中文 / 繁體中文 / English / 日本語**，选择会保存到配置；侧边栏的“项目主页”会打开当前项目仓库。
- 右侧卡片填写路径并自动保存；左侧实时检查配置，错误字段会标红。
- 点“启动游戏”后界面先显示“启动中…”，并每秒检查真正的游戏进程（`Sinmai.exe` /
  `Sinmai.x86_64` / `amdaemon.exe`）。检测到后才会显示“运行中”，不会把只有
  Proton/Wine 包装进程存活误判成游戏已启动。
- 若启动进程已退出但始终没有出现游戏进程，会提示“启动失败：未检测到游戏进程”。
- 启动前如果检测到外部已在运行的 Sinmai / amdaemon 进程，会提示 PID 并阻止重复启动。
- 启动后界面会锁定配置、实时显示输出，完整日志写入状态目录。
- 游戏运行时可点“停止游戏”，会终止该次启动的进程组；兼容层同时请求 `wineserver -k`。
- 若 Aime 登录提示“该 Aime 正在使用中或上次未正常登出”，等待约 15 分钟让服务器释放会话
  后再试；启动器停止游戏时也会请求兼容层正常关闭。
- “运行日志”页可以清空显示或打开日志目录。
- 关闭窗口时若游戏仍在运行，会询问“停止游戏并退出 / 仅关闭窗口 / 取消”。

快捷键：`Ctrl+Enter` 启动，`Esc` 停止，`Ctrl+1/2/3` 切换模式，`Alt+1/2` 切换配置/日志页。

配置保存在 `${XDG_CONFIG_HOME:-~/.config}/maimai-launcher/config.json`，日志保存在 `${XDG_STATE_HOME:-~/.local/state}/maimai-launcher/logs/`。

## 界面预览

`screenshots/` 下有当前显卡与字体环境下的真实 X11 截图：

- `ui-01-proton.png`：Proton 模式
- `ui-02-wine.png`：Wine 模式
- `ui-03-native.png`：Linux 原生模式
- `ui-04-log-empty.png`：空日志页
- `ui-05-running.png`：模拟运行中
- `ui-06-log.png`：模拟运行日志
- `ui-07-small.png`：1020×700 小窗口

## 相关项目

- **`clpsys/sinmai-linux-native`**：原生 Linux Unity 运行层、`run_game.sh` 启动约定、Mono/LD 路径、Cake HTTP 加密、网络认证、Aime 模拟、热键与日志约定。
- 桌面脚本 `SDEZ_1.66.sh`（Proton）与 `SDEZ_1.66-Linux-Native.sh`：Proton 路径、环境变量与原生启动入口的既有约定。

## 测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

测试覆盖配置往返与容错、目录自动检测、Y: 映射、三种启动计划与命令/环境、子进程输出与停止。

## 本地化

界面文案以简体中文为源语言，繁體中文、English 和日本語通过标准 GNU gettext 维护：

```text
src/maimai_launcher/locale/<语言>/LC_MESSAGES/maimai-launcher.po
src/maimai_launcher/locale/<语言>/LC_MESSAGES/maimai-launcher.mo
```

`.po` 是翻译源文件，可用 Poedit、Weblate 等通用工具编辑；`.mo` 是运行时加载的编译文件。新增或修改界面中文文案后执行：

```bash
python3 scripts/update-locales.py           # 提取新文案、合并已有翻译并编译 .mo
python3 scripts/update-locales.py --check   # 检查是否有缺失翻译或过期的 .mo
```

脚本只使用 Python 标准库，不依赖 Babel 或 Qt Linguist 工具链。
