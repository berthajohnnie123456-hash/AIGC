@echo off
rem Rebuild the offline bundle app.js from src/ (requires esbuild; runtime does not).
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
if errorlevel 1 exit /b %errorlevel%
endlocal
