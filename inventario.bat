@echo off
chcp 65001 >nul
cd /d "%~dp0"
set /p ORIGEN=Arrastre aqui la carpeta del dataset (la que tiene A, B, C...) y presione Enter: 
.venv\Scripts\python scripts\extraer_landmarks.py --origen %ORIGEN% --solo-inventario
pause
