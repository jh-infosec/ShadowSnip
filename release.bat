@echo off
setlocal
cd /d "%~dp0"
title Publishing ShadowSnip
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py"
"%PY%" release.py
echo.
pause
