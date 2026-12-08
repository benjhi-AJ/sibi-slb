"""Pantalla del usuario sordo (monitor 2): sin controles y a pantalla completa (RF-30, RNF-17).

El video ocupa al menos el 70 % de la pantalla y la glosa se ve en 56 pt, en
alto contraste, para leerse a 1,5 a 3 m.
"""
from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from . import tema
from .componentes import Chip, VistaVideo, texto, vaciar

FONDO = "#0B0F14"
ESPERA_SALVAPANTALLAS_MS = 5000  # sin traducir nada durante 5 s → salvapantallas


class Salvapantallas(QWidget):
    """Fondo oscuro con el logo SIBI-SLB que se desliza despacio y rebota en los bordes."""

    PASO_MS = 40
    VELOCIDAD = 45.0  # píxeles por segundo: lento, para no distraer ni cansar la vista

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        icono = tema.RECURSOS / "icono.png"
        self._logo = QPixmap(str(icono)) if icono.exists() else QPixmap()
        self._pos = QPointF(80, 80)
        self._vel = QPointF(self.VELOCIDAD, self.VELOCIDAD * 0.6)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._avanzar)
        self.hide()

    def _tamano_bloque(self) -> tuple[float, float]:
        return 520.0, 260.0 if not self._logo.isNull() else 150.0

    def showEvent(self, e) -> None:
        self._timer.start(self.PASO_MS)
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        self._timer.stop()
        super().hideEvent(e)

    def _avanzar(self) -> None:
        ancho, alto = self._tamano_bloque()
        dt = self.PASO_MS / 1000
        x, y = self._pos.x() + self._vel.x() * dt, self._pos.y() + self._vel.y() * dt
        if x < 0 or x + ancho > self.width():
            self._vel.setX(-self._vel.x())
            x = min(max(x, 0), max(self.width() - ancho, 0))
        if y < 0 or y + alto > self.height():
            self._vel.setY(-self._vel.y())
            y = min(max(y, 0), max(self.height() - alto, 0))
        self._pos = QPointF(x, y)
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(FONDO))
        ancho, alto = self._tamano_bloque()
        x, y = self._pos.x(), self._pos.y()
        arriba = y
        if not self._logo.isNull():
            lado = 110.0
            p.drawPixmap(QRectF(x + (ancho - lado) / 2, y, lado, lado), self._logo, QRectF(self._logo.rect()))
            arriba = y + lado + 10
        p.setPen(QColor(tema.NARANJA))
        p.setFont(QFont(tema.TITULOS, 46, QFont.Bold))
        p.drawText(QRectF(x, arriba, ancho, 70), Qt.AlignCenter, "SIBI-SLB")
        p.setPen(QColor("#D1D5DB"))
        p.setFont(QFont(tema.TITULOS, 20))
        p.drawText(QRectF(x, arriba + 70, ancho, 40), Qt.AlignCenter, "Esperando un mensaje…")
        p.end()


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
        self.glosa.setStyleSheet(self.ESTILO_GLOSA)
        self.chips = QHBoxLayout()
        self.chips.addStretch()
        self.chips.addStretch()
        capa = QVBoxLayout(self)
        capa.setContentsMargins(40, 24, 40, 24)
        capa.addLayout(arriba)
        capa.addWidget(self.video, stretch=8)  # ≥ 70 % del alto
        capa.addWidget(self.glosa)
        capa.addLayout(self.chips)
        # Salvapantallas: aparece tras 5 s sin traducción y se quita al instante con la siguiente.
        self._sena_a_texto = False  # True mientras la cámara traduce de seña a texto
        self.salvapantallas = Salvapantallas(self)
        self._inactividad = QTimer(self)
        self._inactividad.setSingleShot(True)
        self._inactividad.setInterval(ESPERA_SALVAPANTALLAS_MS)
        self._inactividad.timeout.connect(self._activar_salvapantallas)
        self._inactividad.start()

    def _actividad(self) -> None:
        """Llega algo que mostrar: se quita el salvapantallas y se reinicia la cuenta de 5 s."""
        if self.salvapantallas.isVisible():
            self.salvapantallas.hide()
        self._inactividad.start()

    def _activar_salvapantallas(self) -> None:
        self.salvapantallas.setGeometry(self.rect())
        self.salvapantallas.raise_()
        self.salvapantallas.show()

    def resizeEvent(self, e) -> None:
        self.salvapantallas.setGeometry(self.rect())
        super().resizeEvent(e)

    def mostrar_en(self, pantalla) -> None:
        """Mueve la ventana al monitor indicado y la pone a pantalla completa."""
        self.hide()
        self.setGeometry(pantalla.geometry())
        self.winId()  # crea la ventana nativa para poder asignarle el monitor
        self.windowHandle().setScreen(pantalla)
        self.showFullScreen()

    def mostrar_fotograma(self, imagen: QImage) -> None:
        self._actividad()
        self.video.mostrar(imagen)

    def poner_cola(self, glosas: list[str]) -> None:
        self._actividad()
        self.glosa.setStyleSheet(self.ESTILO_GLOSA)
        self.glosa.setWordWrap(False)
        vaciar(self.chips)
        self.chips.addStretch()
        self.chips.addStretch()
        for g in glosas[:10]:
            self.chips.insertWidget(self.chips.count() - 1, Chip(g))

    def marcar(self, indice: int, total: int, glosa: str) -> None:
        self._actividad()
        self.glosa.setText(glosa)
        self.estado.setText(f"Seña {indice + 1} de {total}")
        for i in range(1, self.chips.count() - 1):
            self.chips.itemAt(i).widget().estado("hecho" if i - 1 < indice else "actual" if i - 1 == indice else "pendiente")

    def terminar(self) -> None:
        self.estado.setText("Esperando un mensaje del oyente…")
        self._inactividad.start()  # 5 s después de la última seña, salvapantallas

    # --- De seña a texto: el usuario sordo ve la cámara y lo que se va traduciendo ---
    ESTILO_GLOSA = f"font-family:{tema.TITULOS}; font-size: 56pt; font-weight: 700; color: {tema.BLANCO};"
    ESTILO_FRASE = f"font-family:{tema.TITULOS}; font-size: 40pt; font-weight: 700; color: {tema.BLANCO};"

    def empezar_sena_a_texto(self, frase: str = "") -> None:
        """La cámara se activó en «De seña a texto»: se muestra la cámara y la frase que se forma."""
        self._actividad()
        self._sena_a_texto = True
        vaciar(self.chips)
        self.chips.addStretch()
        self.chips.addStretch()
        self.glosa.setStyleSheet(self.ESTILO_FRASE)
        self.glosa.setWordWrap(True)
        self.estado.setStyleSheet(f"font-size: 30px; font-weight: 700; color: {tema.NARANJA};")
        self.estado.setText("Haz tu seña frente a la cámara")
        self.poner_frase(frase)

    def poner_camara(self, imagen: QImage) -> None:
        """Fotograma de la cámara (espejado y con los puntos de la mano). No quita el salvapantallas
        por sí solo: lo quita la mano (``mano_presente``), así con la cámara encendida y nadie
        haciendo señas también aparece a los 5 s."""
        if not self.salvapantallas.isVisible():
            self.video.mostrar(imagen)

    def mano_presente(self) -> None:
        self._actividad()

    def poner_reconocimiento(self, sena: str, confianza: float, modelo: str) -> None:
        if sena:
            tipo = {"MLP": "estática", "GRU": "con movimiento"}.get(modelo, "")
            self.estado.setText(f"Veo: {sena} · {confianza:.0%}" + (f" · {tipo}" if tipo else ""))
        else:
            self.estado.setText("Haz tu seña frente a la cámara")

    def poner_frase(self, frase: str) -> None:
        if not self._sena_a_texto:
            return
        palabras = frase.split()
        self.glosa.setText(" ".join(palabras[-14:]) if palabras else "…")

    def terminar_sena_a_texto(self) -> None:
        self._sena_a_texto = False
        self.estado.setStyleSheet("font-size: 18px; color: #D1D5DB;")
        self.glosa.setStyleSheet(self.ESTILO_GLOSA)
        self.glosa.setWordWrap(False)
        self.glosa.setText("")
        self.video.limpiar()
        self.terminar()
