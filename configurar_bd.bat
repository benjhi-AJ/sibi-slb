@echo off
chcp 65001 >nul
cd /d "%~dp0"
.venv\Scripts\python scripts\configurar_bd.py %*
echo.
pause
