@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Crea los videos de las letras y numeros para deletrear (texto a sena).
echo Elige la foto que el modelo reconoce mejor entre todos los estudiantes.
set /p ORIGEN=Arrastre aqui la carpeta del dataset (la que tiene A, B, C...) y presione Enter: 
.venv\Scripts\python scripts\crear_videos_letras.py --origen %ORIGEN%
pause
