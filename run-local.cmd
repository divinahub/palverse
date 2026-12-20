@echo off
rem Starts Palverse locally (ops\dev\run-local.ps1). Double-click to run.
rem Warning: it connects to the PRODUCTION database: local changes change live data.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ops\dev\run-local.ps1" %*
echo.
echo Palverse stopped (exit code %ERRORLEVEL%).
pause