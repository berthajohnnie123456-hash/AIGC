@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "web\dist\index.html" goto missing
echo Forma - Open http://127.0.0.1:8000/ when startup completes. Ctrl+C to stop.
".venv\Scripts\python.exe" -m uvicorn agent.api:app --host 127.0.0.1 --port 8000
if errorlevel 1 pause
exit /b
:missing
echo Run setup.ps1 first. See README.md.
pause
exit /b 1
