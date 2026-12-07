"""Punto de entrada: ``python -m sibi``."""
from __future__ import annotations

import sys


def main() -> int:
    # En Windows, TensorFlow debe cargarse ANTES que PyQt5: PyQt5 trae su propia
    # copia de msvcp140.dll y, si entra primero, TensorFlow falla con
    # "_pywrap_tensorflow_common.dll ... INITIALIZATION FAILED (0x45A)".
    try:
        import tensorflow  # noqa: F401
    except Exception:  # la app sigue abriendo aunque falte TensorFlow
        pass

    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setApplicationName("SIBI-SLB")

    from sibi.vista import tema

    tema.cargar_fuentes()
    app.setStyleSheet(tema.QSS)

    from sibi.controlador.controlador import Controlador

    controlador = Controlador()
    app.aboutToQuit.connect(controlador.cerrar)
    controlador.mostrar()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
