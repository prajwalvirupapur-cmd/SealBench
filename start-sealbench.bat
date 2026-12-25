@echo off
title SEALBENCH Launcher
cd /d "%~dp0"

echo Starting SEALBENCH Backend on http://127.0.0.1:8000 ...
start "SEALBENCH Backend" cmd /k "cd /d "%~dp0backend" && .venv\Scripts\uvicorn.exe main:app --reload --port 8000"

timeout /t 2 /nobreak >nul

echo Starting SEALBENCH Frontend on http://localhost:5173 ...
start "SEALBENCH Frontend" cmd /k "cd /d "%~dp0frontend" && npm.cmd run dev"

timeout /t 3 /nobreak >nul
start http://localhost:5173

echo.
echo Both servers started in separate windows.
echo Close those windows to stop SEALBENCH.
pause
