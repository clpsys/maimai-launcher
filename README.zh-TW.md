# maimai 啟動器

[简体中文](README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md)

專案主頁：<https://github.com/clpsys/maimai-launcher>

> 本專案是第三方開源工具，與 SEGA、maimai DX 及其營運方沒有任何關聯，也未獲其授權或認可。遊戲及相關素材的權利歸各自權利人所有。

面向 *maimai DX*（`Sinmai`）的完整 Linux 啟動器套件：介面、路徑檢測、Proton/Wine/Linux 原生三種啟動方式、伺服器與卡號配置都在這一套裡。原生執行元件、外掛和 Unity 補丁指令碼屬於獨立專案 [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native)；兩個倉庫各自維護、各自發布，啟動器不會複製一份核心原始碼到自己的倉庫。

- **Proton**：透過 Steam 相容層執行 Windows 版，支援 `Proton Experimental`（推薦）、`Proton 11.0`、`Proton 10.0`，以及其它 Proton 與 GE-Proton；自動設定 Steam Compat 路徑、AppID 與相容字首，自動修復 `Y:` 盤對映。優先使用遊戲目錄裡的 `start.bat`，缺失時自動寫入啟動器內建版本。
- **Wine**：透過獨立 Wine 字首執行 Windows 版，不經過 Steam。
- **Linux 原生**：執行獨立核心包 `maimai-native-core/` 部署出的原生 Unity 執行時。

啟動器內建通用的 `start.bat` 和 `run_game.sh`：遊戲目錄缺少對應指令碼時會在啟動前自動補寫，已有指令碼不會被覆蓋。

啟動器本身不分發 Unity、MelonLoader 或遊戲檔案。

許可證：GPL-3.0-or-later，見 [LICENSE](LICENSE)。

## 目錄結構

```text
maimai-launcher/        # 本倉庫：完整啟動器套件：GUI、配置、三種啟動路徑、打包指令碼
maimai-native-core/     # 獨立核心倉庫 clpsys/sinmai-linux-native 的本地目錄（不在本倉庫內）
```

核心包需要另外從 [clpsys/sinmai-linux-native](https://github.com/clpsys/sinmai-linux-native) 獲取，放在 `maimai-launcher/` 的同級目錄 `maimai-native-core/`，或放到 `~/.local/share/maimai-launcher/maimai-native-core`，或用環境變數 `MAIMAI_NATIVE_CORE=/path/to/core` 指定。找不到核心包時，啟動器仍可使用 Proton/Wine 模式，Linux 原生模式會提示缺少核心包的位置。

## 快速開始

需要 Linux x86_64、Python 3.10+ 和 PyQt6：

```bash
# Ubuntu / Debian
sudo apt install python3-pyqt6
# Fedora
sudo dnf install python3-qt6
```

直接執行：

```bash
./maimai-launcher
```

安裝到應用選單（使用者級，無需 root）：

```bash
./install.sh
```

### Debian / Ubuntu 安裝包

```bash
bash packaging/deb/build-deb.sh
sudo apt install ./dist/maimai-launcher_0.1.7_all.deb
```

或直接 `sudo dpkg -i dist/maimai-launcher_0.1.7_all.deb` 後補裝依賴。deb 會把啟動器裝到
`/usr/lib/maimai-launcher/`、`/usr/bin/maimai-launcher`、桌面選單與圖示目錄；見
[packaging/deb/README.md](packaging/deb/README.md)。

### Arch Linux（PKGBUILD）

```bash
cd packaging/arch-runtime
makepkg -si
cd ../arch
makepkg -si
```

先安裝 `maimai-native-runtime`（原生執行層，`arch=(x86_64)`），再安裝 `maimai-launcher`。
啟動器套件已把執行層列進 `depends`，用 `pacman -U` 或從 AUR 安裝都會一起拉取。
執行層裡只放本專案自行編譯的 C stub、Mono stub、`LinuxQrFix.dll`、`dxbc2spv`、
`spirv-cross`、設定樣板與指令碼；Unity 私有執行庫與遊戲檔案不隨套件分發。

PKGBUILD 依賴 Arch 官方倉庫的 `python-pyqt6`；預設原始碼為倉庫的 `v0.1.8` tag，也支援透過
`MAIMAI_LAUNCHER_SOURCE_URL` / `MAIMAI_LAUNCHER_SOURCE_SHA256` 改用釋出歸檔。詳見
[packaging/arch/README.md](packaging/arch/README.md)。

首次啟動會自動掃描遊戲目錄、Steam、Proton 和原生 Package 目錄；也可以在介面裡選擇，或手動編輯。

## 缺失元件與下載

### Proton 相容性與推薦版本

目前本機實測並通過 `start.bat` 完整啟動流程的 Proton 有三個：

- **Proton Experimental**（`experimental-11.0-20261221-x86_64`）：推薦版本，使用正常 `start.bat` 流程驗證通過。
- **Proton 11.0**（`proton-11.0-3-x86_64`）：在隔離字首中驗證通過。
- **Proton 10.0**（`proton-10.0-4b`）：在原工作字首的副本上會中途退出（退出碼 128）；在全新字首並補齊與主字首相同的 VC++ 執行庫後可以載入遊戲，但完整的 `start.bat + AMDaemon` 流程尚未確認，暫不建議作為預設版本。

`Proton 9.0 (Beta)`、`Proton Hotfix` 以及 SteamLibrary 中的另一份 `Proton - Experimental` 只有約 25–33 KB，缺少 `proton` 指令碼，屬於不完整安裝，未納入相容性驗證。啟動器同時接受其他 Proton 版本和 GE-Proton，並自動讀取實際版本號；非推薦系列會提示未列入驗證範圍，但不會被阻止。

- 在 Steam 庫中搜尋 `Proton Experimental` 並安裝；安裝後指令碼通常位於 `~/.local/share/Steam/steamapps/common/Proton - Experimental/proton`。
- Steam 頁面：<https://store.steampowered.com/app/1493710/Proton_Experimental/>
- Proton 專案主頁：<https://github.com/ValveSoftware/Proton>

啟動器的 Proton 頁面會顯示讀取到的實際版本，檢測到 Experimental 系列時標記為推薦版本。Proton 頁面還會列出工作方式：自動設定 Steam Compat 路徑、AppID 與相容字首，自動修復 `Y:` 盤對映，自動切換 Windows 著色器與 Linux 適配庫，並在缺少 `start.bat` 時寫入內建版本。

### 沒有原生 Unity 時

安裝 `maimai-native-runtime` 執行層套件（Arch）之後，啟動器會自動偵測系統裡的執行層。
缺少 Unity 執行庫時，點「下載 Unity Linux Support」（或直接點啟動）會確認後從 Unity
官方 CDN 下載約 264 MB 的支援包、在本機替 `LinuxPlayer` 打補丁並部署到遊戲目錄，
完成後再繼續啟動。

Unity 的 LinuxPlayer 與執行庫屬於 Unity Technologies 的私有版權物，本專案不隨套件
分發，只提供官方下載網址與自動補丁流程。

原生模式需要 **Unity 2018.4.7f1 Linux Playback Support**（changeset `b9a993fd1334`，官方 pkg 約 264 MB）：

```text
https://download.unity3d.com/download_unity/b9a993fd1334/MacEditorTargetInstaller/UnitySetup-Linux-Support-for-Editor-2018.4.7f1.pkg
```

也可以檢視 Unity 編輯器歸檔頁：<https://unity.com/releases/editor/archive>。從獨立核心倉庫獲取核心原始碼後，用核心包安裝（會自動把 `LinuxPlayer` 修補為 `Sinmai.x86_64` 並部署 Mono/Unity 執行庫）：

```bash
git clone https://github.com/clpsys/sinmai-linux-native.git maimai-native-core
cd maimai-native-core
bash scripts/install.sh --download-unity --patch-shaders /path/to/Package
```

也可以讓核心包指令碼從 Unity 官方 CDN 下載並校驗（MD5 `a936a7bdc463b424ec8042fd8a24fadf`）：

```bash
python3 tools/fetch_unity_linux_support.py
```

啟動器的 Linux 原生頁面會檢測 `Sinmai.x86_64` 與 Unity 執行庫；缺失時會顯示官方下載連結，並給出到核心包定位的入口。

## 三種啟動方式

### Linux 原生（使用 `maimai-native-core`）

原生核心包 `maimai-native-core/` 由獨立專案 [`clpsys/sinmai-linux-native`](https://github.com/clpsys/sinmai-linux-native) 維護，在本倉庫之外單獨發佈。其 [README](https://github.com/clpsys/sinmai-linux-native) 與 [`scripts/run_game.sh`](https://github.com/clpsys/sinmai-linux-native/blob/master/scripts/run_game.sh) 定義了原生執行方式，本啟動器與核心包按它實現：

配置項：`原生遊戲目錄`、可選的 `額外啟動引數` 與“優先使用 `run_game.sh`”。

預設執行原生遊戲目錄內的 `run_game.sh`；指令碼不存在時，啟動前會寫入啟動器內建版本（已有指令碼不覆蓋）。關閉“優先使用 run_game.sh”開關時，按該倉庫的約定直接執行：

```text
Sinmai.x86_64 -force-glcore -screen-fullscreen 0 -screen-width 1080 -screen-height 1920 \
  --melonloader.disablestartscreen
```

並設定：

- `MONO_PATH`：`Sinmai_Data/Managed`、`MelonLoader/net35`、`MelonLoader/Dependencies/SupportModules`、`MelonLoader/Managed`、`Mods`
- `LD_LIBRARY_PATH`：`Sinmai_Data/Mono/x86_64`、`Sinmai_Data/MonoBleedingEdge/x86_64`、`Sinmai_Data/Plugins/x86_64`
- 存在 `Sinmai_Data/Plugins/x86_64/libv4l2_filter.so` 時設定 `LD_PRELOAD`

額外引數按 `shlex` 規則拆分成引數列表；例如 `--music 8 --difficulty 3 --autoplay None`。

該倉庫提供的原生能力（由執行層本身實現，啟動器只負責呼叫）：

- 原生 Linux Unity 啟動與 GLCore Shader 轉譯
- PowerOn 網路認證與超時重試
- Cake HTTP 加密與端點適配
- Aime 長按 Enter 刷卡模擬
- 小鍵盤熱鍵：`Keypad5` 切換 AutoPlay、`Keypad4/6` 前後跳轉、`KeypadEnter` 暫停/繼續
- `.sh` 啟動器彩色分級日誌與 `MAIMAI_LOG_FILE`

如果只需要圖形介面，啟動器預設走 `run_game.sh`，會沿用上述指令碼行為；介面會把 `MAIMAI_NO_COLOR=1` 傳給指令碼，避免日誌裡混入終端顏色控制碼。

內建指令碼的行為約定：

- 附加參數會原樣透傳給遊戲（例如 `--music 8 --difficulty 3`），啟動器不會吞掉或改寫。
- 指令碼以遊戲的退出碼結束；`run_game.sh` 取管道中 `Sinmai.x86_64` 的狀態，不會因為 `tee` 成功而把崩潰報成 0。
- `start.bat` 會先等待 `amdaemon.exe` 啟動就緒，再拉起 `Sinmai.exe`，避免競態導致的啟動失敗。
- 螢幕參數預設 `-screen-fullscreen 0 -screen-width 1080 -screen-height 1920`，可用環境變數 `MAIMAI_SCREEN_ARGS` 覆蓋。

原生模式首次轉譯 Shader 需要核心包內的 `build/dxbc2spv`。啟動器發現該工具缺失時，會自動在核心包目錄執行 `make tools`（需要 `make` 和 `libvkd3d-shader` 開發標頭檔案）；構建失敗會顯示 `make` 的輸出。也可以手動執行：

```bash
cd maimai-native-core
make tools
```

### 網路與卡號

啟動器側欄的“網路與卡號”頁面會讀寫當前遊戲目錄（Windows 相容層為 `<遊戲目錄>/Package`，原生為 `<原生遊戲目錄>`）中的三份配置：

- `net_config.ini`：伺服器地址、協議（`auto` / `lite` / `poweron`）、`keychip_id`、`board_id`、`game_id`、`title_ver`，以及保留的 `region_code`、`ssl_verify`、`timeout_sec`
- `DEVICE/aime.txt`：20 位十六進位制 Aime 卡號（10 位元組）；如果 `segatools.ini` 了 `[AIME] aimePath`，會寫入它指向的檔案
- `segatools.ini`：`[DNS] AimeDB` 與 `[AIME] AimeDBPort`，預設 `aime.mumur.net:22345`

常用操作：

- 伺服器預設：`Mumur · play.mumur.net`、`國服 Lite · at.sys-allnet.cn`，也可以直接輸入自定義域名、IP:埠或完整 URL
- “測試伺服器”只做 TCP 連通性測試，不代替遊戲內 ALL.NET 認證
- 主配置頁右下角的“快捷填卡號”會直接跳轉到卡號輸入框；支援“從剪貼簿貼上”和“從當前檔案讀取”
- 修改在下次啟動遊戲時生效；切換啟動方式或頁面時會自動儲存，校驗失敗會停留在當前頁並顯示原因
- 寫入採用原子替換，並保留 `net_config.ini` / `segatools.ini` 中已有的註釋和未知鍵

### Proton

配置項：`遊戲目錄`、`Steam 目錄`、`Proton 指令碼`、`Compat 字首`。

支援範圍：

啟動確認：Proton/Wine 啟動前會檢查目前字首是否缺少 VC++ 2012 執行庫（`msvcr110.dll`、`msvcp110.dll`、`vcomp110.dll`）。缺失時會彈窗說明下載網址與安裝位置，使用者手動確認後才會從微軟官方下載安裝包、校驗 SHA256，並靜默安裝到目前字首；安裝完成後自動繼續啟動，選擇取消則不會啟動。

實測結果（本機）：

- **Proton Experimental 11.0**：推薦版本，`start.bat` 完整流程驗證通過；啟動器會自動讀取 `version` 檔案並顯示實際版本。
- **Proton 11.0**：隔離字首驗證通過。
- **Proton 10.0**：原工作字首副本上中途退出；全新字首補齊 VC++ 執行庫後可以載入，但完整 `start.bat + AMDaemon` 流程未確認，暫不建議作為預設版本。
- **其他 Proton 與 GE-Proton**：可以嘗試，啟動器按同一套 Steam Compat 環境變數執行，並提示未列入推薦驗證範圍。
- `Proton 9.0 (Beta)`、`Proton Hotfix` 及 SteamLibrary 中的另一份 Experimental 目錄缺少 `proton` 指令碼，屬於不完整安裝，未測試。

#### 粉屏修復：原生/Windows 著色器自動切換

原生模式會把 `Sinmai_Data` 裡的 Unity 著色器資產原地改成 Linux GLSL，並留下
`.maimai-native-shaders-patched` 標記與 `.orig` 原始備份。Proton/Wine 走 D3D11，
不能讀取這些 GLSL 資產，否則會顯示粉屏。啟動器會在每次啟動時自動切換：

- **啟動 Proton 或 Wine**：如果檢測到原生 Shader 標記，從 `.orig` 還原
  `unity_builtin_extra`、`unity default resources`、`globalgamemanagers.assets`、
  `resources.assets`，移除標記，並停用 `LinuxQrFix.dll`、恢復 `AdxHidIoMod.dll`。
- **啟動 Linux 原生**：如果當前是 Windows 原始著色器，呼叫核心包的
  `tools/patch_game.py` 重新轉譯，寫入標記，並切回 `LinuxQrFix.dll`。

因此同一個遊戲目錄可以在 Proton/Wine 和原生模式之間來回切換。原始 `.orig`
備份始終保留；沒有 `.orig` 時，如果再次需要轉譯會提示先恢復遊戲檔案。
如果手工切換資產導致狀態不一致，啟動前準備階段會修正或給出明確錯誤。

啟動時會：

1. 確認 `Package/Sinmai.exe` 與 Proton 指令碼存在；`start.bat` 缺失時寫入啟動器內建版本。
2. 將 `pfx/dosdevices/y:` 指向 `<遊戲目錄>/Package`（可透過選項關閉）。
3. 設定 `STEAM_COMPAT_CLIENT_INSTALL_PATH`、`STEAM_COMPAT_DATA_PATH`、`STEAM_COMPAT_APP_ID`。
4. 設定與既有桌面指令碼一致的 `WINEDLLOVERRIDES`、`WINEDEBUG`、`OPENSSL_ia32cap`。
5. 執行 `proton run cmd.exe /c start.bat`。

### Wine

配置項：`遊戲目錄`、`Wine 可執行檔案`、`Wine 字首`。啟動時設定 `WINEPREFIX` 與相同的 DLL override，執行 `wine cmd.exe /c start.bat`（`start.bat` 缺失時寫入啟動器內建版本），同樣支援修復 `Y:` 對映。

## 介面操作

- 側邊欄切換 `Proton` / `Wine` / `Linux 原生`，以及 `啟動配置` / `執行日誌` / `網路與卡號`。
- 側邊欄的“語言”可選 **簡體中文 / 繁體中文 / English / 日本語**，選擇會儲存到配置；側邊欄的“專案主頁”會開啟當前專案倉庫。
- 右側卡片填寫路徑並自動儲存；左側實時檢查配置，錯誤欄位會標紅。
- 點“啟動遊戲”後介面先顯示“啟動中…”，並每秒檢查真正的遊戲程序（`Sinmai.exe` /
  `Sinmai.x86_64` / `amdaemon.exe`）。檢測到後才會顯示“執行中”，不會把只有
  Proton/Wine 包裝程序存活誤判成遊戲已啟動。
- 若啟動程序已退出但始終沒有出現遊戲程序，會提示“啟動失敗：未檢測到遊戲程序”。
- 啟動前如果檢測到外部已在執行的 Sinmai / amdaemon 程序，會提示 PID 並阻止重複啟動。
- 啟動後介面會鎖定配置、實時顯示輸出，完整日誌寫入狀態目錄。
- 遊戲執行時可點“停止遊戲”，會終止該次啟動的程序組；相容層同時請求 `wineserver -k`。
- 若 Aime 登入提示“該 Aime 正在使用中或上次未正常登出”，等待約 15 分鐘讓伺服器釋放會話
  後再試；啟動器停止遊戲時也會請求相容層正常關閉。
- “執行日誌”頁可以清空顯示或開啟日誌目錄。
- 關閉視窗時若遊戲仍在執行，會詢問“停止遊戲並退出 / 僅關閉視窗 / 取消”。

快捷鍵：`Ctrl+Enter` 啟動，`Esc` 停止，`Ctrl+1/2/3` 切換模式，`Alt+1/2` 切換配置/日誌頁。

配置儲存在 `${XDG_CONFIG_HOME:-~/.config}/maimai-launcher/config.json`，日誌儲存在 `${XDG_STATE_HOME:-~/.local/state}/maimai-launcher/logs/`。

## 介面預覽

`screenshots/` 下有當前顯示卡與字型環境下的真實 X11 截圖：

- `ui-01-proton.png`：Proton 模式
- `ui-02-wine.png`：Wine 模式
- `ui-03-native.png`：Linux 原生模式
- `ui-04-log-empty.png`：空日誌頁
- `ui-05-running.png`：模擬執行中
- `ui-06-log.png`：模擬執行日誌
- `ui-07-small.png`：1020×700 小視窗

## 相關專案

- **`clpsys/sinmai-linux-native`**：原生 Linux Unity 執行層、`run_game.sh` 啟動約定、Mono/LD 路徑、Cake HTTP 加密、網路認證、Aime 模擬、熱鍵與日誌約定。
- 桌面指令碼 `SDEZ_1.66.sh`（Proton）與 `SDEZ_1.66-Linux-Native.sh`：Proton 路徑、環境變數與原生啟動入口的既有約定。

## 測試

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

測試覆蓋配置往返與容錯、目錄自動檢測、Y: 對映、三種啟動計劃與命令/環境、子程序輸出與停止。

## 本地化

介面文案以簡體中文為源語言，繁體中文、English 和日本語透過標準 GNU gettext 維護：

```text
src/maimai_launcher/locale/<語言>/LC_MESSAGES/maimai-launcher.po
src/maimai_launcher/locale/<語言>/LC_MESSAGES/maimai-launcher.mo
```

`.po` 是翻譯原始檔，可用 Poedit、Weblate 等通用工具編輯；`.mo` 是執行時載入的編譯檔案。新增或修改介面中文文案後執行：

```bash
python3 scripts/update-locales.py           # 提取新文案、合併已有翻譯並編譯 .mo
python3 scripts/update-locales.py --check   # 檢查是否有缺失翻譯或過期的 .mo
```

指令碼只使用 Python 標準庫，不依賴 Babel 或 Qt Linguist 工具鏈。
