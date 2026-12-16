@echo off
setlocal
cd /d "%~dp0"
set "PSHOST=pwsh.exe"
where pwsh.exe >nul 2>nul
if errorlevel 1 set "PSHOST=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe"
"%PSHOST%" -NoProfile -File "%~dp0start-codex.ps1"
if errorlevel 1 pause
exit /b
