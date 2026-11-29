@echo off
title LightGPT Launcher (Proxy 4035 + Desktop)
set "ROOT=%~dp0"
set "PROXY=%ROOT%proxy"
set "PY=%PROXY%\.venv\Scripts\python.exe"

echo [1/2] Iniciando proxy LightGPT na porta 4035...
start "LightGPT Proxy (4035)" /D "%PROXY%" "%PY%" -m app.main

timeout /t 2 /nobreak >nul

echo [2/2] Abrindo LightGPT Desktop...
start "LightGPT Desktop" /D "%ROOT%desktop" "%PY%" "%ROOT%desktop\lightgpt.py"
