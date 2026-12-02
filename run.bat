@echo off
title PS Remote Play - 50 Mbps
cd /d "%~dp0"

if not exist "%ProgramFiles(x86)%\Sony\PS Remote Play\RemotePlay.exe" (
    echo [!] PS Remote Play not found in "%ProgramFiles(x86)%\Sony\PS Remote Play"
    echo     Install version 5.x first - see README.
    pause
    exit /b 1
)

start "" "%ProgramFiles(x86)%\Sony\PS Remote Play\RemotePlay.exe"
timeout /t 5 >nul
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0hide-toolbar.ps1"
