# Arch Linux 原生运行时包

`maimai-native-runtime` 安装原生 Linux 运行层中**可以合法分发**的部分：

- 8 个 C stub 动态库（`libamdaemon_api`、`libCake`、`libchimelib_dll`、`libcri_mana_vpx`、
  `libcri_ware_unity`、`libPreLoad`、`libQR_Image`、`libv4l2_filter`）
- Mono 兼容 stub（`libgdiplus`、`libkernel32`、`libntdll`）
- `LinuxQrFix.dll` 与配置模板
- 着色器转译工具（`dxbc2spv`、`spirv-cross`、`libvkd3d-shader.so.1`）
- 安装脚本与 `run_game.sh`

**不含** Unity 的私有运行库（`Sinmai.x86_64`、`lib/unity`）与任何游戏数据。
缺少 Unity 运行库时，`install.sh` 会自动从 Unity 官方 CDN 下载 Unity 2018.4.7f1
Linux Playback Support（约 264 MB）并在本机打补丁；启动器界面也能触发同一流程。

## 构建

```bash
cd packaging/arch-runtime
makepkg -si
```

`PKGBUILD` 的 `check()` 会断言包内不含 `bin/Sinmai.x86_64`、`lib/unity` 与
`Sinmai_Data*`，并对脚本做 `bash -n`、对 Python 工具做 AST 解析、对 `.so` 做 `ldd`。

## 安装后

- 运行层位于 `/usr/lib/maimai-native-runtime/`
- 启动器（`maimai-launcher`）已把本包列进 `depends`，装启动器时会一并拉取
- 首次启动缺失 Unity 运行库时，启动器会提示并从 Unity 官方 CDN 下载补齐

## payload 来源

`maimai-native-runtime-payload.tar.zst` 由 `maimai-native-core` 的
`scripts/build-runtime-payload.sh`（`NO_UNITY=1`）生成，不含 Unity 私有文件。
更新 payload 后需要同步 `PKGBUILD` 里的 `_payload_sha256`。

## 许可

本项目代码为 GPL-3.0-or-later；Unity 相关文件的版权归 Unity Technologies，
不随本包分发。详见包内 `/usr/share/licenses/maimai-native-runtime/NOTICE`。
