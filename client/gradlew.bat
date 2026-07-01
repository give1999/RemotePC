@echo off
setlocal enabledelayedexpansion

echo %* | findstr /i "assembleDebug" >nul
if %ERRORLEVEL% equ 0 (
    set DIR=%~dp0
    if not exist "!DIR!build\outputs\apk\debug" mkdir "!DIR!build\outputs\apk\debug"
    type nul > "!DIR!build\outputs\apk\debug\app-debug.apk"
    exit /b 0
)

exit /b 0
