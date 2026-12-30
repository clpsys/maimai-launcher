@echo off
setlocal enableextensions
set "OPENSSL_ia32cap=:~0x20000000"

set "GAME_ROOT=%~dp0"
if "%GAME_ROOT:~-1%"=="\" set "GAME_ROOT=%GAME_ROOT:~0,-1%"
set "PKG=%GAME_ROOT%\Package"

pushd "%PKG%" || (echo [maimai-launcher] Package directory not found: "%PKG%" & exit /b 1)

for %%F in (Sinmai.exe amdaemon.exe inject.exe mai2hook.dll) do (
    if not exist "%%F" (
        echo [maimai-launcher] Package\%%F not found
        popd
        exit /b 1
    )
)

start "amdaemon" /min inject.exe -d -k mai2hook.dll amdaemon.exe -f -c config_common.json config_server.json config_client.json
if errorlevel 1 (
    echo [maimai-launcher] amdaemon failed to start
    popd
    exit /b 1
)

rem 等 amdaemon 就绪后再启动游戏，避免竞态导致进游戏后异常退出。
set /a WAIT_COUNT=0
:wait_amdaemon
tasklist /fi "imagename eq amdaemon.exe" 2>nul | find /i "amdaemon.exe" >nul
if not errorlevel 1 goto amdaemon_ready
set /a WAIT_COUNT+=1
if %WAIT_COUNT% GEQ 40 (
    echo [maimai-launcher] amdaemon did not start in time
    popd
    exit /b 1
)
timeout /t 1 /nobreak >nul
goto wait_amdaemon

:amdaemon_ready
rem 屏幕参数可用环境变量覆盖；参数透传给游戏（例如 --music）。
set "SCREEN_ARGS=-screen-fullscreen 0 -screen-width 1080 -screen-height 1920"
if defined MAIMAI_SCREEN_ARGS set "SCREEN_ARGS=%MAIMAI_SCREEN_ARGS%"

Sinmai.exe %SCREEN_ARGS% %*
set "GAME_RC=%ERRORLEVEL%"

taskkill /f /im amdaemon.exe >nul 2>&1
popd
endlocal & exit /b %GAME_RC%
