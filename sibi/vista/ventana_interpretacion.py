"""Pantalla del usuario sordo (monitor 2): sin controles y a pantalla completa (RF-30, RNF-17).

El video ocupa al menos el 70 % de la pantalla y la glosa se ve en 56 pt, en
alto contraste, para leerse a 1,5 a 3 m.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import tema
from .componentes import Chip, VistaVideo, texto, vaciar

FONDO = "#0B0F14"


class VentanaInterpretacion(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("SIBI-SLB · Pantalla del usuario sordo")
        self.setObjectName("sordo")
        self.setStyleSheet(f"#sordo {{ background:{FONDO}; }} QLabel {{ color: {tema.BLANCO}; }}")
        self.setCursor(Qt.BlankCursor)
        marca = texto("SIBI-SLB", ajustar=False)
        marca.setStyleSheet(f"font-family:{tema.TITULOS}; font-size: 22px; font-weight: 700; color: {tema.NARANJA};")
        self.estado = texto("Esperando un mensaje del oyente…", ajustar=False)
        self.estado.setStyleSheet("font-size: 18px; color: #D1D5DB;")
        arriba = QHBoxLayout()
        arriba.addWidget(marca)
        arriba.addStretch()
        arriba.addWidget(self.estado)
        self.video = VistaVideo("", "#11161C", 18)
        self.glosa = texto("", alinear=Qt.AlignCenter, ajustar=False)
        self.glosa.setStyleSheet(f"font-family:{tema.TITULOS}; font-size: 56pt; font-weight: 700; color: {tema.BLANCO};")
        self.chips = QHBoxLayout()
        self.chips.addStretch()
        self.chips.addStretch()
        capa = QVBoxLayout(self)
        capa.setContentsMargins(40, 24, 40, 24)
        capa.addLayout(arriba)
        capa.addWidget(self.video, stretch=8)  # ≥ 70 % del alto
        capa.addWidget(self.glosa)
        capa.addLayout(self.chips)

    def mostrar_en(self, pantalla) -> None:
        """Mueve la ventana al monitor indicado y la pone a pantalla completa."""
        self.hide()
        self.setGeometry(pantalla.geometry())
        self.winId()  # crea la ventana nativa para poder asignarle el monitor
        self.windowHandle().setScreen(pantalla)
        self.showFullScreen()

    def mostrar_fotograma(self, imagen: QImage) -> None:
        self.video.mostrar(imagen)

    def poner_cola(self, glosas: list[str]) -> None:
        vaciar(self.chips)
        self.chips.addStretch()
        self.chips.addStretch()
        for g in glosas[:10]:
            self.chips.insertWidget(self.chips.count() - 1, Chip(g))

    def marcar(self, indice: int, total: int, glosa: str) -> None:
        self.glosa.setText(glosa)
        self.estado.setText(f"Seña {indice + 1} de {total}")
        for i in range(1, self.chips.count() - 1):
            self.chips.itemAt(i).widget().estado("hecho" if i - 1 < indice else "actual" if i - 1 == indice else "pendiente")

    def terminar(self) -> None:
        self.estado.setText("Esperando un mensaje del oyente…")
