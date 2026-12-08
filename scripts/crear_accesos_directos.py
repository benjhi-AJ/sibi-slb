"""Instala SIBI-LSB como aplicación: accesos directos en el Escritorio y en el menú Inicio.

    .venv\\Scripts\\python scripts\\crear_accesos_directos.py

Los accesos directos abren la app con ``pythonw`` (sin la ventana negra de la
consola) desde la carpeta del programa. Si algo falla al abrir, el detalle queda
en ``%APPDATA%\\SIBI-LSB\\sibi.log``. Se puede volver a ejecutar sin problema
(por ejemplo, si se mueve la carpeta del programa).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RECURSOS = RAIZ / "sibi" / "vista" / "recursos"
NOMBRE = "SIBI-LSB"


def crear_icono() -> Path:
    """icono.ico (varios tamaños) a partir de icono.png."""
    ico = RECURSOS / "icono.ico"
    png = RECURSOS / "icono.png"
    if not ico.exists() or ico.stat().st_mtime < png.stat().st_mtime:
        from PIL import Image

        Image.open(png).convert("RGBA").save(
            ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def carpetas_destino() -> list[Path]:
    """Escritorio y menú Inicio del usuario (también si el Escritorio está en OneDrive)."""
    ps = ("[Environment]::GetFolderPath('Desktop'); [Environment]::GetFolderPath('Programs')")
    salida = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                            check=True).stdout.splitlines()
    return [Path(p.strip()) for p in salida if p.strip()]


def crear_acceso(lnk: Path, destino: Path, argumentos: str, carpeta: Path, icono: Path) -> None:
    def c(s: str) -> str:  # comillas simples de PowerShell
        return "'" + str(s).replace("'", "''") + "'"

    ps = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({c(lnk)}); "
          f"$s.TargetPath = {c(destino)}; $s.Arguments = {c(argumentos)}; "
          f"$s.WorkingDirectory = {c(carpeta)}; $s.IconLocation = {c(str(icono) + ',0')}; "
          f"$s.Description = 'SIBI-LSB: Sistema de Interpretación Bidireccional Inteligente - Lengua de Señas Boliviana'; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)


def main() -> int:
    pythonw = RAIZ / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        print("No se encontró .venv\\Scripts\\pythonw.exe: ejecute primero instalar.bat")
        return 1
    icono = crear_icono()
    for carpeta in carpetas_destino():
        viejo = carpeta / "SIBI-SLB.lnk"  # nombre anterior, escrito por error
        if viejo.exists():
            viejo.unlink()
        lnk = carpeta / f"{NOMBRE}.lnk"
        crear_acceso(lnk, pythonw, "-m sibi", RAIZ, icono)
        print(f"Acceso directo creado: {lnk}")
    return 0


if __name__ == "__main__":
    if os.name != "nt":
        sys.exit("Solo para Windows.")
    sys.exit(main())
