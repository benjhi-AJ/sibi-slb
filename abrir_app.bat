@echo off
chcp 65001 >nul
cd /d "%~dp0"
.venv\Scripts\python -m sibi
if errorlevel 1 pause
