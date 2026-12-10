@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_installer.ps1" %*
set RC=%ERRORLEVEL%
pause
exit /b %RC%
