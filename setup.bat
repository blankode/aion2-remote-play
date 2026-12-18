@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  py -m venv .venv || goto fail
) else (
  python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
echo Setup complete.
exit /b 0
:fail
echo Setup failed. Verify Python is installed.
pause
exit /b 1
