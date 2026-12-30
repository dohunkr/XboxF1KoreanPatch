@echo off
chcp 65001 >nul
title EA SPORTS F1 25 원본 복구
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Action restore
echo.
pause
