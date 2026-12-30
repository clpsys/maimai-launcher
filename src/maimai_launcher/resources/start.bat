@echo off
setlocal
set "OPENSSL_ia32cap=:~0x20000000"

pushd "%~dp0Package" || exit /b 1

if not exist "Sinmai.exe" (
    echo [maimai-launcher] Package\Sinmai.exe not found
    popd
    exit /b 1
)
if not exist "amdaemon.exe" (
    echo [maimai-launcher] Package\amdaemon.exe not found
    popd
    exit /b 1
)
if not exist "inject.exe" (
    echo [maimai-launcher] Package\inject.exe not found
    popd
    exit /b 1
)
if not exist "mai2hook.dll" (
    echo [maimai-launcher] Package\mai2hook.dll not found
    popd
    exit /b 1
)

start /min inject.exe -d -k mai2hook.dll amdaemon.exe -f -c config_common.json config_server.json config_client.json
if errorlevel 1 (
    echo [maimai-launcher] amdaemon failed to start
    popd
    exit /b 1
)

Sinmai.exe -screen-fullscreen 1 -screen-width 1080 -screen-height 1920
set "GAME_RC=%ERRORLEVEL%"

taskkill /f /im amdaemon.exe >nul 2>&1
popd
exit /b %GAME_RC%
