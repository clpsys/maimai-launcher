# maimai Launcher

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md)

Project homepage: <https://github.com/clpsys/maimai-launcher>

> This is an independent open-source project and is not affiliated with, endorsed by, or authorized by SEGA or the operators of maimai DX. All game-related trademarks and assets belong to their respective owners.

A complete Linux launcher suite for *maimai DX* (`Sinmai`), with GUI, path detection, three launch modes (Proton, Wine, Linux native) and server/card configuration in one package. The native runtime components, plugins and Unity patch scripts belong to the independent project [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native); the two repositories are maintained and released separately, and the launcher does not copy the core source into its repository.

- **Proton**: runs the Windows version through Steam's compatibility layer. Supports `Proton Experimental` (recommended), `Proton 11.0`, `Proton 10.0`, other Proton builds and GE-Proton; sets Steam Compat paths, AppID and compatibility prefix automatically, and repairs the `Y:` drive mapping automatically. Uses the game directory's `start.bat` when present and writes a bundled version when missing.
- **Wine**: runs the Windows version through a standalone Wine prefix without Steam.
- **Linux native**: runs the native Unity runtime deployed by the standalone core package `maimai-native-core/`.

The launcher bundles generic `start.bat` and `run_game.sh` scripts: when the game directory lacks them, they are written before launch, while existing scripts are never overwritten.

The launcher does not distribute Unity, MelonLoader or any game files.

License: GPL-3.0-or-later, see [LICENSE](LICENSE).

## Directory layout

```text
maimai-launcher/        # this repository: complete launcher suite (GUI, config, three launch paths, packaging scripts)
maimai-native-core/     # local directory for the independent core repository clpsys/sinmai-linux-native (not in this repository)
```

The core package is obtained separately from [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native). Place it next to `maimai-launcher/` as `maimai-native-core/`, put it at `~/.local/share/maimai-launcher/maimai-native-core`, or set `MAIMAI_NATIVE_CORE=/path/to/core`. Without a core package, Proton/Wine modes still work and Linux native mode reports where the core package is missing.

## Quick start

Requires Linux x86_64, Python 3.10+ and PyQt6:

```bash
# Ubuntu / Debian
sudo apt install python3-pyqt6
# Fedora
sudo dnf install python3-qt6
```

Run directly:

```bash
./maimai-launcher
```

Install to the application menu (per-user, no root required):

```bash
./install.sh
```

### Debian / Ubuntu package

```bash
bash packaging/deb/build-deb.sh
sudo apt install ./dist/maimai-launcher_0.1.7_all.deb
```

Or install `dist/maimai-launcher_0.1.8_all.deb` with `sudo dpkg -i` and install missing dependencies. The deb installs the launcher under `/usr/lib/maimai-launcher/`, provides `/usr/bin/maimai-launcher`, and adds desktop menu entries and icons; see [packaging/deb/README.md](packaging/deb/README.md).

### Arch Linux (PKGBUILD)

```bash
cd packaging/arch-runtime
makepkg -si
cd ../arch
makepkg -si
```

Install `maimai-native-runtime` (the native runtime layer, `arch=(x86_64)`) first, then `maimai-launcher`. The launcher package lists the runtime in `depends`, so `pacman -U` or an AUR install pulls both. The runtime package carries only what this project compiles itself: C stubs, Mono stubs, `LinuxQrFix.dll`, `dxbc2spv`, `spirv-cross`, config templates and scripts. Unity's proprietary runtime libraries and game files are not distributed with it.

The PKGBUILD depends on `python-pyqt6` from the official Arch repositories; the default source is the repository's `v0.1.8` tag, and `MAIMAI_LAUNCHER_SOURCE_URL` / `MAIMAI_LAUNCHER_SOURCE_SHA256` can select a release archive instead. See [packaging/arch/README.md](packaging/arch/README.md).

The first launch scans game directories, Steam, Proton and the native Package directory automatically; paths can also be selected in the UI or edited manually.

## Missing components and downloads

### Proton compatibility and recommended version

Three Proton builds were tested on this machine and completed the full `start.bat` launch flow:

- **Proton Experimental** (`experimental-11.0-20261221-x86_64`): recommended; verified with the normal `start.bat` flow.
- **Proton 11.0** (`proton-11.0-3-x86_64`): verified in an isolated prefix.
- **Proton 10.0** (`proton-10.0-4b`): exits midway (exit code 128) on a copy of the original working prefix; it can load the game in a fresh prefix after adding the same VC++ runtime libraries as the main prefix, but the full `start.bat + AMDaemon` flow is not yet confirmed, so it is not recommended as the default.

`Proton 9.0 (Beta)`, `Proton Hotfix` and the other `Proton - Experimental` directory under SteamLibrary are only about 25–33 KB and lack the `proton` script, so they are incomplete installations and were not included in the compatibility tests. The launcher also accepts other Proton versions and GE-Proton and reads the actual version automatically; builds outside the recommended range are flagged as unverified but are not blocked.

- Search for `Proton Experimental` in the Steam library and install it; the script is usually at `~/.local/share/Steam/steamapps/common/Proton - Experimental/proton`.
- Steam page: <https://store.steampowered.com/app/1493710/Proton_Experimental/>
- Proton project homepage: <https://github.com/ValveSoftware/Proton>

The Proton page shows the detected version and marks Experimental builds as recommended. It also documents how the launcher works: setting Steam Compat paths, AppID and compatibility prefix automatically, repairing the `Y:` drive mapping automatically, switching Windows shaders and Linux plugin libraries automatically, and writing a bundled `start.bat` when missing.

### When Unity Linux native support is missing

After installing the `maimai-native-runtime` package (Arch), the launcher detects the
runtime layer on the system. When the Unity runtime libraries are missing, clicking
"Download Unity Linux Support" (or just starting the game) asks for confirmation,
downloads the ~264 MB support package from Unity's official CDN, patches
`LinuxPlayer` on this machine and deploys it to the game directory, then continues
the launch.

Unity's LinuxPlayer and runtime libraries are proprietary to Unity Technologies and
are not distributed with this project; only the download URL and the automatic
patching flow are provided.

Linux native mode requires **Unity 2018.4.7f1 Linux Playback Support** (changeset `b9a993fd1334`, official package about 264 MB):

```text
https://download.unity3d.com/download_unity/b9a993fd1334/MacEditorTargetInstaller/UnitySetup-Linux-Support-for-Editor-2018.4.7f1.pkg
```

You can also visit the Unity editor archive: <https://unity.com/releases/editor/archive>. After obtaining the core source from the independent core repository, use its installer (it patches `LinuxPlayer` into `Sinmai.x86_64` and deploys the Mono/Unity runtimes):

```bash
git clone https://github.com/clpsys/sinmai-linux-native.git maimai-native-core
cd maimai-native-core
bash scripts/install.sh --download-unity --patch-shaders /path/to/Package
```

The core package script can also download and verify the official Unity CDN file (MD5 `a936a7bdc463b424ec8042fd8a24fadf`):

```bash
python3 tools/fetch_unity_linux_support.py
```

The Linux native page checks for `Sinmai.x86_64` and the Unity runtime; when missing it shows the official download link and provides an entry to the core package location.

## Three launch modes

### Linux native (using `maimai-native-core`)

The native core package `maimai-native-core/` is maintained and released by the independent project [`clpsys/sinmai-linux-native`](https://github.com/clpsys/sinmai-linux-native) outside this repository. Its [README](https://github.com/clpsys/sinmai-linux-native) and [`scripts/run_game.sh`](https://github.com/clpsys/sinmai-linux-native/blob/master/scripts/run_game.sh) define the native launch conventions that this launcher implements:

Options: `native game directory`, an optional `extra launch arguments` value and "Prefer `run_game.sh`".

By default the launcher runs `run_game.sh` inside the native game directory; when the script is missing it writes the bundled launcher version before launch (existing scripts are not overwritten). When "Prefer `run_game.sh`" is disabled, it starts the game directly using the repository conventions:

```text
Sinmai.x86_64 -force-glcore -screen-fullscreen 0 -screen-width 1080 -screen-height 1920 \
  --melonloader.disablestartscreen
```

and sets:

- `MONO_PATH`: `Sinmai_Data/Managed`, `MelonLoader/net35`, `MelonLoader/Dependencies/SupportModules`, `MelonLoader/Managed`, `Mods`
- `LD_LIBRARY_PATH`: `Sinmai_Data/Mono/x86_64`, `Sinmai_Data/MonoBleedingEdge/x86_64`, `Sinmai_Data/Plugins/x86_64`
- `LD_PRELOAD` when `Sinmai_Data/Plugins/x86_64/libv4l2_filter.so` exists

Extra arguments are split by `shlex` rules; for example `--music 8 --difficulty 3 --autoplay None`.

Native capabilities provided by the runtime layer (the launcher only invokes them):

- Native Linux Unity launch and GLCore shader translation
- PowerOn network authentication and timeout retries
- Cake HTTP encryption and endpoint adaptation
- Aime long-press Enter card swipe simulation
- Keypad hotkeys: `Keypad5` toggles AutoPlay, `Keypad4/6` seeks, `KeypadEnter` pauses/resumes
- Colored `.sh` launcher logs and `MAIMAI_LOG_FILE`

With the GUI, the launcher uses `run_game.sh` by default and passes `MAIMAI_NO_COLOR=1` to avoid terminal color codes in logs.

Bundled script behavior:

- Extra arguments are forwarded to the game unchanged (e.g. `--music 8 --difficulty 3`).
- Scripts exit with the game's exit code; `run_game.sh` takes the status of `Sinmai.x86_64` from the pipeline, so a crash is never masked by a successful `tee`.
- `start.bat` waits for `amdaemon.exe` to become ready before starting `Sinmai.exe`, avoiding startup races.
- Screen arguments default to `-screen-fullscreen 0 -screen-width 1080 -screen-height 1920` and can be overridden with `MAIMAI_SCREEN_ARGS`.

The first native-mode shader translation needs `build/dxbc2spv` inside the core package. When the launcher detects that the tool is missing, it runs `make tools` in the core package automatically (requires `make` and `libvkd3d-shader` development headers); failures show the `make` output. It can also be built manually:

```bash
cd maimai-native-core
make tools
```

### Network and card

The "Network & Card" page reads and writes three configuration pieces in the current game directory (for Windows compatibility layers `<game directory>/Package`, for native `<native game directory>`):

- `net_config.ini`: server address, protocol (`auto` / `lite` / `poweron`), `keychip_id`, `board_id`, `game_id`, `title_ver`, plus preserved `region_code`, `ssl_verify`, `timeout_sec`
- `DEVICE/aime.txt`: 20-digit hexadecimal Aime card number (10 bytes); if `segatools.ini` sets `[AIME] aimePath`, the file it points to is written
- `segatools.ini`: `[DNS] AimeDB` and `[AIME] AimeDBPort`, default `aime.mumur.net:22345`

Common operations:

- Server presets: `Mumur · play.mumur.net`, `CN Lite · at.sys-allnet.cn`, or enter a custom hostname, IP:port or full URL
- "Test server" only tests TCP connectivity and does not replace in-game ALL.Net authentication
- "Quick card fill" on the main configuration page jumps to the card field; supports "Paste from clipboard" and "Load from current file"
- Changes take effect on the next launch; switching launch mode or page saves automatically, and validation failures stay on the current page with a reason
- Writes are atomic and preserve comments and unknown keys in `net_config.ini` / `segatools.ini`

### Proton

Options: `game directory`, `Steam directory`, `Proton script`, `Compat prefix`.

Supported range:

Launch check: before a Proton/Wine launch the launcher checks whether the current prefix is missing the VC++ 2012 runtime libraries (`msvcr110.dll`, `msvcp110.dll`, `vcomp110.dll`). When they are missing it shows a dialog with the download URL and install location; only after the user confirms does it download the official Microsoft installer, verify its SHA256 and silently install it into the current prefix. After installation it continues the launch automatically; cancelling does not start the game.

Test results (this machine):

- **Proton Experimental 11.0**: recommended; the full `start.bat` flow passed, and the launcher reads the `version` file automatically and shows the actual version.
- **Proton 11.0**: verified in an isolated prefix.
- **Proton 10.0**: exits midway on a copy of the original working prefix; it loads in a fresh prefix after adding the VC++ runtime libraries, but the full `start.bat + AMDaemon` flow is unconfirmed, so it is not recommended as the default.
- **Other Proton and GE-Proton**: can be tried with the same Steam Compat environment variables; the launcher notes that they are outside the recommended/verified range.
- `Proton 9.0 (Beta)`, `Proton Hotfix` and the other Experimental directory under SteamLibrary lack the `proton` script; these are incomplete installations and were not tested.

#### Pink-screen fix: automatic native/Windows shader switching

Native mode rewrites the Unity shader assets in `Sinmai_Data` into Linux GLSL in place and leaves a `.maimai-native-shaders-patched` marker with `.orig` backups of the originals. Proton/Wine use D3D11 and cannot read those GLSL assets; otherwise the screen turns pink. The launcher switches them before every launch:

- **Launch Proton or Wine**: if the native shader marker is present, restore `unity_builtin_extra`, `unity default resources`, `globalgamemanagers.assets` and `resources.assets` from `.orig`, remove the marker, disable `LinuxQrFix.dll` and restore `AdxHidIoMod.dll`.
- **Launch Linux native**: if the current assets are original Windows shaders, run the core package's `tools/patch_game.py` to translate them again, write the marker, and switch back to `LinuxQrFix.dll`.

The same game directory can therefore switch between Proton/Wine and native mode repeatedly. Original `.orig` backups are always kept; without `.orig`, a later translation asks to restore the game files first. If a manual asset change leaves an inconsistent state, launch preparation fixes it or reports a clear error.

At launch the launcher:

1. Confirms `Package/Sinmai.exe` and the Proton script exist; writes a bundled `start.bat` if missing.
2. Points `pfx/dosdevices/y:` to `<game directory>/Package` (can be disabled).
3. Sets `STEAM_COMPAT_CLIENT_INSTALL_PATH`, `STEAM_COMPAT_DATA_PATH`, `STEAM_COMPAT_APP_ID`.
4. Sets `WINEDLLOVERRIDES`, `WINEDEBUG`, `OPENSSL_ia32cap` matching the existing desktop scripts.
5. Runs `proton run cmd.exe /c start.bat`.

### Wine

Options: `game directory`, `Wine executable`, `Wine prefix`. Launch sets `WINEPREFIX` and the same DLL overrides, then runs `wine cmd.exe /c start.bat` (writes a bundled `start.bat` if missing), also repairing the `Y:` mapping.

## UI

- The sidebar switches between `Proton` / `Wine` / `Linux native` and `Configuration` / `Logs` / `Network & Card`.
- The sidebar "Language" selector offers **简体中文 / 繁體中文 / English / 日本語** and saves the choice to config; "Project homepage" opens this repository.
- The right card edits paths and saves automatically; the left side checks configuration in real time and marks invalid fields in red.
- Pressing "Launch game" first shows "Starting…" and checks for real game processes (`Sinmai.exe` / `Sinmai.x86_64` / `amdaemon.exe`) every second. Only then does it show "Running", so a wrapper process alone is never mistaken for a running game.
- If the launched process exits and no game process ever appears, it reports "Launch failed: game process not detected".
- External running Sinmai / amdaemon processes are detected before launch, shown with PID, and block duplicate launches.
- While running, configuration is locked and output streams in real time; the full log is written to the state directory.
- "Stop game" terminates the process group started by this launcher; compatibility layers also request `wineserver -k`.
- If Aime login reports "this Aime is in use or the previous logout did not complete", wait about 15 minutes for the server to release the session; stopping the game also requests a clean compatibility-layer shutdown.
- The "Logs" page can clear the display or open the log directory.
- Closing the window while the game is running asks: "Stop game and exit / Close window only / Cancel".

Shortcuts: `Ctrl+Enter` launches, `Esc` stops, `Ctrl+1/2/3` switches mode, `Alt+1/2` switches configuration/log pages.

Configuration is saved at `${XDG_CONFIG_HOME:-~/.config}/maimai-launcher/config.json`; logs at `${XDG_STATE_HOME:-~/.local/state}/maimai-launcher/logs/`.

## Screenshots

`screenshots/` contains real X11 screenshots from the current GPU and font environment:

- `ui-01-proton.png`: Proton mode
- `ui-02-wine.png`: Wine mode
- `ui-03-native.png`: Linux native mode
- `ui-04-log-empty.png`: empty log page
- `ui-05-running.png`: simulated running state
- `ui-06-log.png`: simulated runtime log
- `ui-07-small.png`: 1020×700 small window

## Related projects

- **`clpsys/sinmai-linux-native`**: native Linux Unity runtime layer, `run_game.sh` launch convention, Mono/LD paths, Cake HTTP encryption, network authentication, Aime simulation, hotkeys and logging conventions.
- Desktop scripts `SDEZ_1.66.sh` (Proton) and `SDEZ_1.66-Linux-Native.sh`: existing conventions for Proton paths, environment variables and the native launch entry.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Tests cover configuration round-trips and tolerance, directory auto-detection, Y: mapping, the three launch plans and their commands/environments, subprocess output and stopping.

## Localization

UI strings use Simplified Chinese as the source language; Traditional Chinese, English and Japanese are maintained with standard GNU gettext:

```text
src/maimai_launcher/locale/<language>/LC_MESSAGES/maimai-launcher.po
src/maimai_launcher/locale/<language>/LC_MESSAGES/maimai-launcher.mo
```

`.po` files are the translation sources and can be edited with Poedit, Weblate or other gettext tools; `.mo` is the compiled file loaded at runtime. After adding or changing Chinese UI source strings, run:

```bash
python3 scripts/update-locales.py           # extract new strings, merge translations and compile .mo
python3 scripts/update-locales.py --check   # check for missing translations or stale .mo files
```

The script uses only the Python standard library and does not depend on Babel or the Qt Linguist toolchain.
