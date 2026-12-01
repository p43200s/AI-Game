@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "_bin" mkdir "_bin"
if not exist "_runtime" mkdir "_runtime"

:: 透過 conhost.exe 啟動，確保視窗右上角關閉事件 (CTRL_CLOSE_EVENT) 與游標重繪完全相容
start "" conhost.exe powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0_src\main.ps1"