#!/bin/bash
set -uo pipefail

cd "$(dirname "$0")"
GAME_DIR="$PWD"
PLAYER="$GAME_DIR/Sinmai.x86_64"
LOG_FILE="${MAIMAI_LOG_FILE:-/tmp/sinmai_stdout.log}"

# 默认输出彩色日志；仅在显式关闭时禁用，不依赖终端是否为 TTY。
# 关闭方式：MAIMAI_NO_COLOR=1 或 CLICOLOR=0。
if [ "${MAIMAI_NO_COLOR:-0}" = "1" ] || [ "${CLICOLOR:-1}" = "0" ]; then
    CLR_RESET=''; CLR_BOLD=''; CLR_DIM=''; CLR_RED=''; CLR_GREEN=''; CLR_YELLOW=''; CLR_CYAN=''; CLR_MAGENTA=''
else
    CLR_RESET=$'\033[0m'; CLR_BOLD=$'\033[1m'; CLR_DIM=$'\033[2m'
    CLR_RED=$'\033[1;31m'; CLR_GREEN=$'\033[1;32m'; CLR_YELLOW=$'\033[1;33m'
    CLR_CYAN=$'\033[1;36m'; CLR_MAGENTA=$'\033[1;35m'
fi

log_info()  { printf '%s[INFO]%s %s\n'  "$CLR_CYAN"   "$CLR_RESET" "$*"; }
log_ok()    { printf '%s[ OK ]%s %s\n' "$CLR_GREEN"  "$CLR_RESET" "$*"; }
log_warn()  { printf '%s[WARN]%s %s\n' "$CLR_YELLOW" "$CLR_RESET" "$*"; }
log_error() { printf '%s[ERROR]%s %s\n' "$CLR_RED"   "$CLR_RESET" "$*" >&2; }

printf '%s%s%s\n' "$CLR_MAGENTA" "============================================================" "$CLR_RESET"
printf '%s%s%s\n' "$CLR_MAGENTA" "        maimai DX  ·  Sinmai Linux Native 启动器          " "$CLR_RESET"
printf '%s%s%s\n\n' "$CLR_MAGENTA" "============================================================" "$CLR_RESET"

if [ -z "${DISPLAY:-}" ] && [ -e "/tmp/.X11-unix/X0" ]; then
    export DISPLAY=:0
fi

if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -e "$XDG_RUNTIME_DIR/wayland-0" ]; then
    export WAYLAND_DISPLAY=wayland-0
fi

log_info "正在启动 maimai DX Linux 原生版..."
log_info "Display: DISPLAY=${DISPLAY:-<unset>}, WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-<unset>}"
log_info "Runtime: $GAME_DIR"
log_info "Game data: $GAME_DIR/Sinmai_Data"

if [ ! -x "$PLAYER" ]; then
    log_error "找不到可执行文件: $PLAYER"
    exit 127
fi
log_ok "找到原生播放器: $PLAYER"

if [ -f "$GAME_DIR/Sinmai_Data/Plugins/x86_64/libCake.so" ]; then
    log_ok "Cake Linux 适配库已找到"
else
    log_warn "未找到 libCake.so，游戏联网/加密功能可能不可用"
fi

export MONO_PATH="$GAME_DIR/Sinmai_Data/Managed:$GAME_DIR/MelonLoader/net35:$GAME_DIR/MelonLoader/Dependencies/SupportModules:$GAME_DIR/MelonLoader/Managed:$GAME_DIR/Mods"
export LD_LIBRARY_PATH="$GAME_DIR/Sinmai_Data/Mono/x86_64:$GAME_DIR/Sinmai_Data/MonoBleedingEdge/x86_64:$GAME_DIR/Sinmai_Data/Plugins/x86_64:${LD_LIBRARY_PATH:-}"

if [ -f "$GAME_DIR/Sinmai_Data/Plugins/x86_64/libv4l2_filter.so" ]; then
    export LD_PRELOAD="$GAME_DIR/Sinmai_Data/Plugins/x86_64/libv4l2_filter.so${LD_PRELOAD:+:$LD_PRELOAD}"
fi

log_info "输出日志: $LOG_FILE"
printf '%s%s%s\n' "$CLR_DIM" "------------------------------------------------------------" "$CLR_RESET"

SCREEN_ARGS=(-force-glcore -screen-fullscreen 0 -screen-width 1080 -screen-height 1920)
if [ -n "${MAIMAI_SCREEN_ARGS:-}" ]; then
    # 允许用环境变量覆盖屏幕参数，例如 "-screen-fullscreen 0 -screen-width 720 -screen-height 1280"
    read -r -a SCREEN_ARGS <<< "$MAIMAI_SCREEN_ARGS"
fi

"$PLAYER" "${SCREEN_ARGS[@]}" --melonloader.disablestartscreen "$@" 2>&1 | tee "$LOG_FILE"
# 管道退出码取 PIPESTATUS[0]，否则 tee 成功会把游戏崩溃掩盖成 0。
exit "${PIPESTATUS[0]}"
