"""Detección de monitores (RF-31 a RF-33, decisiones 3 y 4 del diseño).

Con Windows en modo Extender (Windows + P), Qt ve dos pantallas y la ventana
de interpretación se abre a pantalla completa en el monitor que no es el
principal. En modo Duplicar Qt ve una sola pantalla: se trata como un solo
monitor y las señas se muestran en la ventana principal (degradación, no error).
"""
from __future__ import annotations

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtGui import QGuiApplication, QScreen


def elegir_pantalla(nombres: list[str], principal: str, preferida: str = "") -> str | None:
    """Nombre del monitor para la interpretación, o None si solo hay uno.

    Usa el preferido si sigue conectado y no es el principal; si no, el primer
    monitor que no sea el principal.
    """
    secundarias = [n for n in nombres if n != principal]
    if not secundarias:
        return None
    return preferida if preferida in secundarias else secundarias[0]


class GestorPantallas(QObject):
    """Avisa cuando se conecta o desconecta un monitor."""

    cambio = pyqtSignal(object)  # QScreen de interpretación o None

    def __init__(self, preferida: str = "") -> None:
        super().__init__()
        self.preferida = preferida
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _s: self._emitir())
        app.screenRemoved.connect(lambda _s: self._emitir())
        app.primaryScreenChanged.connect(lambda _s: self._emitir())

    def pantallas(self) -> list[QScreen]:
        return QGuiApplication.screens()

    def pantalla_interpretacion(self) -> QScreen | None:
        pantallas = self.pantallas()
        principal = QGuiApplication.primaryScreen()
        nombre = elegir_pantalla([p.name() for p in pantallas], principal.name() if principal else "", self.preferida)
        return next((p for p in pantallas if p.name() == nombre), None)

    def _emitir(self) -> None:
        self.cambio.emit(self.pantalla_interpretacion())
