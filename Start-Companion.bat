@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else (
    set "PY_EXE=python"
)

if not exist ".env" (
    "%PY_EXE%" sts2_doctor.py --init-files >nul 2>&1
)

echo Launching STS2 Cyber Companion HUD...
start "" "%PY_EXE%" main.py
