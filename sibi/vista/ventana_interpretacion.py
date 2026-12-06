"""Ventana de interpretación: segundo monitor, frente al usuario sordo (RF-30, RNF-17).

Sin controles y a pantalla completa. El video ocupa al menos el 70 % de la
pantalla y la glosa se muestra en 48 pt o más, en alto contraste, para leerse
a 1,5 a 3 m.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

ESTILO = "background-color: #000000; color: #FFFFFF;"


class PanelSenas(QWidget):
    """Video de la seña y su glosa. Se usa en la pantalla 2 y en la ventana principal."""

    def __init__(self, tam_glosa: int = 48, parent=None) -> None:
        super().__init__(parent)
        self.setStyleSheet(ESTILO)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.video = QLabel(alignment=Qt.AlignCenter)
        self.video.setMinimumSize(320, 180)
        self.glosa = QLabel(alignment=Qt.AlignCenter)
        self.glosa.setStyleSheet(f"font-size: {tam_glosa}pt; font-weight: bold; color: #FFD400;")
        capa = QVBoxLayout(self)
        capa.addWidget(self.video, stretch=8)  # ~80 % del alto para el video
        capa.addWidget(self.glosa, stretch=2)

    def mostrar_fotograma(self, imagen: QImage) -> None:
        pix = QPixmap.fromImage(imagen).scaled(self.video.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.video.setPixmap(pix)

    def mostrar_glosa(self, texto: str) -> None:
        self.glosa.setText(texto)

    def limpiar(self) -> None:
        self.video.clear()
        self.glosa.clear()


class VentanaInterpretacion(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("SIBI-SLB · Interpretación")
        self.setStyleSheet(ESTILO)
        self.setCursor(Qt.BlankCursor)
        self.panel = PanelSenas(tam_glosa=56)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.addWidget(self.panel)

    def mostrar_en(self, pantalla) -> None:
        """Mueve la ventana al monitor indicado y la pone a pantalla completa."""
        self.hide()
        self.setGeometry(pantalla.geometry())
        self.winId()  # crea la ventana nativa para poder asignarle el monitor
        self.windowHandle().setScreen(pantalla)
        self.showFullScreen()
