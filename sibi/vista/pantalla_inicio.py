"""P01 · Inicio."""
from __future__ import annotations

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import tema
from .componentes import CirculoIcono, texto


class TarjetaOpcion(QFrame):
    """Tarjeta grande de 400 x 330 (Traducir en azul marino, Entrenar en naranja)."""

    pulsada = pyqtSignal()

    def __init__(self, titulo: str, detalle: str, icono: str, fondo: str, color_texto: str,
                 fondo_icono: str, color_icono: str) -> None:
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(titulo)
        self.setFixedSize(400, 330)
        self.setObjectName("tarjetaOpcion")
        self.setStyleSheet(f"#tarjetaOpcion {{ background:{fondo}; border-radius: 18px; }} "
                           f"#tarjetaOpcion:focus {{ border: 4px solid {tema.AZUL}; }}")
        capa = QVBoxLayout(self)
        capa.setContentsMargins(40, 44, 40, 40)
        capa.setSpacing(16)
        circulo = CirculoIcono(icono, fondo_icono, color_icono, 104, 48)
        capa.addWidget(circulo, alignment=Qt.AlignHCenter)
        t = texto(titulo, alinear=Qt.AlignCenter)
        t.setStyleSheet(f"font-family:{tema.TITULOS}; font-size: 30px; font-weight: 700; color:{color_texto}; background: transparent;")
        d = texto(detalle, alinear=Qt.AlignCenter)
        d.setStyleSheet(f"font-size: 15px; color:{color_texto}; background: transparent;")
        capa.addWidget(t)
        capa.addWidget(d)
        capa.addStretch()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self.pulsada.emit()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.pulsada.emit()
        else:
            super().keyPressEvent(e)


class PantallaInicio(QWidget):
    ir_traducir = pyqtSignal()
    ir_entrenar = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        traducir = TarjetaOpcion("TRADUCIR", "Convierte señas en texto y voz, o texto y voz en señas", "mano",
                                 tema.AZUL_MARINO, tema.BLANCO, tema.NARANJA, tema.BLANCO)
        entrenar = TarjetaOpcion("ENTRENAR", "Enséñale al sistema nuevas señas estáticas y con movimiento", "entrenar",
                                 tema.NARANJA, tema.TEXTO, tema.BLANCO, tema.AZUL_MARINO)
        traducir.pulsada.connect(self.ir_traducir.emit)
        entrenar.pulsada.connect(self.ir_entrenar.emit)
        tarjetas = QHBoxLayout()
        tarjetas.setSpacing(40)
        tarjetas.addStretch()
        tarjetas.addWidget(traducir)
        tarjetas.addWidget(entrenar)
        tarjetas.addStretch()

        pie = QHBoxLayout()
        candado = QLabel()
        candado.setPixmap(tema.pixmap_svg(tema.icono_svg("candado", tema.TEXTO_2), QSize(16, 16)))
        pie.addStretch()
        pie.addWidget(candado)
        pie.addWidget(texto("Toca una opción para comenzar · Entrenar pide acceso docente", "secundario", ajustar=False))
        pie.addStretch()

        capa = QVBoxLayout(self)
        capa.addStretch(2)
        capa.addWidget(texto("¡Hola! ¿Qué quieres hacer hoy?", "display", alinear=Qt.AlignCenter))
        capa.addWidget(texto("Sistema intérprete de Lengua de Señas Boliviana", "secundario", alinear=Qt.AlignCenter))
        capa.addSpacing(32)
        capa.addLayout(tarjetas)
        capa.addSpacing(24)
        capa.addLayout(pie)
        capa.addStretch(3)
