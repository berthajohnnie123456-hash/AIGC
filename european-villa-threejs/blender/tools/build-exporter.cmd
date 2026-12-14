@echo off
rem Rebuild exporter.bundle.js (dev only). Resolves three / addons from the workspace web/node_modules.
setlocal
set "HERE=%~dp0"
set "WORKSPACE=%HERE%..\..\.."
set "NODE_PATH=%WORKSPACE%\web\node_modules"
call "%WORKSPACE%\web\node_modules\.bin\esbuild.cmd" "%HERE%exporter-entry.js" --bundle --format=iife --target=es2020 --minify --legal-comments=none --outfile="%HERE%exporter.bundle.js"
if errorlevel 1 exit /b %errorlevel%
endlocal
