@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Configura PostgreSQL para SIBI-SLB y pasa ahi los datos locales.
echo La contrasena se pide sin mostrarla y se guarda solo en esta computadora.
.venv\Scripts\python scripts\configurar_postgres.py %*
pause
