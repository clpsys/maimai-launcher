# Debian/Ubuntu 原生运行时包

`maimai-native-runtime` 的 deb 版本，内容与 Arch 的 `packaging/arch-runtime/` 一致：
只装本项目自行编译的 C stub、Mono 兼容 stub、`LinuxQrFix.dll`、`dxbc2spv`、
`spirv-cross`、配置模板和安装脚本，安装到 `/usr/lib/maimai-native-runtime/`。

不包含 Unity 私有运行库（`Sinmai.x86_64`、`lib/unity`）与任何游戏数据；缺少时
`install.sh` 或启动器会从 Unity 官方 CDN 下载并打补丁。

## 构建

```bash
bash packaging/deb-runtime/build-deb.sh
```

产物：`dist/maimai-native-runtime_0.1.0_amd64.deb` 与 `.sha256`。
payload 取自 `packaging/arch-runtime/maimai-native-runtime-payload.tar.zst`。

## 安装

```bash
sudo dpkg -i dist/maimai-native-runtime_0.1.0_amd64.deb
```

`maimai-launcher` 的 deb 已把本包列进 `Depends`，两个包一起安装即可。
