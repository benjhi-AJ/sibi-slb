"""Punto de entrada: ``python -m sibi`` (o el acceso directo «SIBI-LSB», que usa pythonw sin consola)."""
from __future__ import annotations

import sys
import traceback


def _registro_sin_consola() -> None:
    """Con pythonw (acceso directo) no hay consola: los mensajes y errores van a un archivo
    %APPDATA%\\SIBI-LSB\\sibi.log, para poder revisarlos si algo falla."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from sibi.config import carpeta_config

    carpeta = carpeta_config()
    carpeta.mkdir(parents=True, exist_ok=True)
    registro = open(carpeta / "sibi.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or registro
    sys.stderr = sys.stderr or registro


def main() -> int:
    _registro_sin_consola()
    # TensorFlow debe cargarse ANTES que PyQt5: PyQt5 trae una msvcp140.dll antigua y,
    # si se carga primero, TensorFlow falla con «DLL load failed» en Windows.
    try:
        import tensorflow  # noqa: F401
    except ImportError:
        pass  # la app avisará después si falta el modelo
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication, QMessageBox

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setApplicationName("SIBI-LSB")

    try:
        from sibi.vista import tema

        tema.cargar_fuentes()
        app.setStyleSheet(tema.QSS)

        from sibi.controlador.controlador import Controlador

        controlador = Controlador()
        app.aboutToQuit.connect(controlador.cerrar)
        controlador.mostrar()
    except Exception:
        detalle = traceback.format_exc()
        print(detalle, file=sys.stderr)
        QMessageBox.critical(None, "SIBI-LSB", "La aplicación no pudo iniciar.\n\n" + detalle[-1500:])
        return 1
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
