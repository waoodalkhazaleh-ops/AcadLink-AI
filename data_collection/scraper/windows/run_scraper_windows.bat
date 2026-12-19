@echo off
REM ============================================================
REM  Run the AcadLink-AI scraper on Windows (works from any folder)
REM ============================================================
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [setup] Creating virtual environment...
    py -3 -m venv .venv || python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    ".venv\Scripts\python.exe" -m playwright install chromium
)

".venv\Scripts\python.exe" run_scraper.py %*
echo.
echo Done. Exit code: %ERRORLEVEL%
