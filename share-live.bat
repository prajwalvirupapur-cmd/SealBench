@echo off
title SEALBENCH Live Share (Backend + Cloudflare Tunnel)
cd /d "%~dp0"

echo ========================================================
echo  SEALBENCH Live Share
echo  Starts your real PyTorch/TrustMark/LPIPS backend and
echo  exposes it over a free HTTPS link for GitHub Pages.
echo ========================================================
echo.

echo [1/2] Starting SEALBENCH Backend on http://127.0.0.1:8000 ...
start "SEALBENCH Backend" cmd /k "cd /d "%~dp0backend" && set SEALBENCH_CORS_ORIGINS=https://prajwalvirupapur-cmd.github.io,http://localhost:5173 && .venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000"

timeout /t 4 /nobreak >nul

echo [2/2] Starting Cloudflare Tunnel ...
echo Copy the https://....trycloudflare.com URL below and paste it
echo into the red "Backend not reachable" bar on:
echo   https://prajwalvirupapur-cmd.github.io/SealBench/
echo.
cloudflared tunnel --url http://127.0.0.1:8000

pause
