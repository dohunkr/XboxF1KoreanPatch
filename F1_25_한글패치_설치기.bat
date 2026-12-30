@echo off
chcp 65001 >nul
title EA SPORTS F1 25 Xbox Game Pass 한글패치 원클릭 설치기
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Action install
echo.
pause
