@echo off
setlocal
cd /d "%~dp0"
wsl.exe -d ubuntu22 --exec bash inference/start.sh
if errorlevel 1 pause
