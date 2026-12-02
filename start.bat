@echo off
title ClearMatch AP — Lean Six Sigma Autonomous AP Launcher
echo ============================================================
echo   ClearMatch AP — Starting Backend & Frontend Services
echo ============================================================

if not exist "backend\venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at backend\venv.
    echo Run: python -m venv backend\venv ^&^& backend\venv\Scripts\pip.exe install -r backend\requirements.txt
    pause
    exit /b 1
)

if not exist "sample_invoices\01_happy_path_apex_cloud.pdf" (
    echo Generating 8 sample invoice PDFs...
    backend\venv\Scripts\python.exe backend\generate_samples.py
)

echo Launching FastAPI Backend on http://127.0.0.1:8000 ...
start "ClearMatch AP Backend" cmd /k "cd /d %~dp0backend && venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak > nul

echo Launching Vite React Frontend on http://127.0.0.1:5173 ...
start "ClearMatch AP Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo Services launched! Open http://127.0.0.1:5173 in your browser.
echo Press any key to close this launcher window (servers stay running).
pause > nul
