@echo off
cd /d "%~dp0"
if not exist pairing.json (
  echo Copy pairing.json from your own InputBridge host into this folder.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  call setup.bat
  if errorlevel 1 exit /b 1
)
.venv\Scripts\python.exe client.py
pause
