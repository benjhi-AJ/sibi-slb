@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === SIBI-LSB: instalacion (solo la primera vez) ===
where py >nul 2>nul
if errorlevel 1 (
  echo No se encontro Python. Instale Python 3.11 desde python.org y marque "Add python.exe to PATH".
  pause & exit /b 1
)
py -3.11 --version >nul 2>nul
if errorlevel 1 (
  echo No se encontro Python 3.11. Instale Python 3.11 de 64 bits desde python.org.
  pause & exit /b 1
)
if not exist .venv (
  echo Creando el entorno virtual...
  py -3.11 -m venv .venv || (pause & exit /b 1)
)
echo Instalando paquetes (puede tardar 10 a 20 minutos la primera vez)...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Hubo un error al instalar. Revise la seccion "Errores comunes" de INICIO_RAPIDO.md
  pause & exit /b 1
)
echo Creando los accesos directos SIBI-LSB (Escritorio y menu Inicio)...
.venv\Scripts\python scripts\crear_accesos_directos.py
echo.
echo Listo. Abra la app con el icono SIBI-LSB del Escritorio o del menu Inicio.
pause
