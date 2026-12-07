"""Componentes reutilizables de la interfaz (Figma: «Componentes»)."""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from . import tema


def boton(texto: str, tipo: str = "primario", icono: str | None = None, color_icono: str | None = None) -> QPushButton:
    """Botón del Figma. Tipos: primario, acento, secundario, peligro, fantasma, chico."""
    b = QPushButton(texto)
    b.setProperty("tipo", tipo)
    b.setCursor(Qt.PointingHandCursor)
    if icono:
        por_defecto = {"primario": tema.BLANCO, "peligro": tema.BLANCO}.get(tipo, tema.AZUL_MARINO)
        b.setIcon(tema.icono(icono, color_icono or por_defecto))
        b.setIconSize(QSize(18, 18))
    return b


def texto(contenido: str = "", estilo: str = "", ajustar: bool = True, alinear=None) -> QLabel:
    """Etiqueta con un estilo del tema: display, titulo, subtitulo, resultado, etiqueta, secundario, terciario."""
    lbl = QLabel(contenido)
    if estilo:
        lbl.setObjectName(estilo)
    lbl.setWordWrap(ajustar)
    if alinear is not None:
        lbl.setAlignment(alinear)
    return lbl


class Tarjeta(QFrame):
    """Superficie blanca con borde y esquinas de 16 px."""

    def __init__(self, parent=None, relleno: int = 24, espacio: int = 12) -> None:
        super().__init__(parent)
        self.setObjectName("tarjeta")
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(relleno, relleno, relleno, relleno)
        self.capa.setSpacing(espacio)


class Insignia(QLabel):
    """Insignia de estado: Activo, Inactivo, Pendiente, Rechazado, Info."""

    def __init__(self, estado: str, fondo: str | None = None, color: str | None = None) -> None:
        super().__init__(estado)
        self.poner(estado, fondo, color)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def poner(self, estado: str, fondo: str | None = None, color: str | None = None) -> None:
        f, c = tema.INSIGNIAS.get(estado, (tema.AZUL_SUAVE, tema.AZUL_MARINO))
        self.setText(estado)
        self.setStyleSheet(f"background:{fondo or f}; color:{color or c}; border-radius: 12px; "
                           f"padding: 4px 12px; font-size: 12px; font-weight: 800;")


class CirculoIcono(QLabel):
    """Icono dentro de un círculo de color (tarjetas de Inicio y ventanas de acceso)."""

    def __init__(self, nombre: str, fondo: str, color: str, diametro: int = 80, tam_icono: int = 36) -> None:
        super().__init__()
        self.setFixedSize(diametro, diametro)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(f"background:{fondo}; border-radius:{diametro // 2}px;")
        self.setPixmap(tema.pixmap_svg(tema.icono_svg(nombre, color), QSize(tam_icono, tam_icono)))


class BarraSuperior(QFrame):
    """Barra superior de 72 px: logo, «SIBI-SLB», migas de pan y acciones a la derecha."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("barraSuperior")
        self.setFixedHeight(72)
        logo = QLabel()
        logo.setPixmap(tema.logo(40))
        self.migas = texto("Inicio", "migas", ajustar=False)
        marca = QVBoxLayout()
        marca.setSpacing(0)
        marca.addWidget(texto("SIBI-SLB", "marca", ajustar=False))
        marca.addWidget(self.migas)
        self.derecha = QHBoxLayout()
        self.derecha.setSpacing(12)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(32, 0, 32, 0)
        capa.addWidget(logo)
        capa.addSpacing(8)
        capa.addLayout(marca)
        capa.addStretch()
        capa.addLayout(self.derecha)

    def poner_migas(self, migas: str) -> None:
        self.migas.setText(migas)


class VistaVideo(QLabel):
    """Muestra fotogramas (QImage) escalados sin deformar, sobre fondo oscuro."""

    def __init__(self, texto_vacio: str = "", fondo: str = tema.FONDO_CAMARA, radio: int = 16) -> None:
        super().__init__(texto_vacio)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 200)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setStyleSheet(f"background:{fondo}; color:#D1D5DB; border-radius:{radio}px; font-size: 15px;")
        self._vacio = texto_vacio

    def mostrar(self, imagen: QImage) -> None:
        self.setPixmap(QPixmap.fromImage(imagen).scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def limpiar(self, mensaje: str | None = None) -> None:
        self.clear()
        self.setText(self._vacio if mensaje is None else mensaje)


class Chip(QLabel):
    """Palabra en la cola de reproducción (P03) o frase reconocida (P02)."""

    ESTILOS = {
        "pendiente": f"background:{tema.BLANCO}; color:{tema.TEXTO_2}; border: 2px solid {tema.AZUL_SUAVE};",
        "actual": f"background:{tema.NARANJA}; color:{tema.TEXTO};",
        "hecho": f"background:{tema.EXITO_SUAVE}; color:{tema.EXITO};",
    }

    def __init__(self, contenido: str, estado: str = "pendiente") -> None:
        super().__init__(contenido)
        self._base = contenido
        self.estado(estado)

    def estado(self, estado: str) -> None:
        self.setText(("✓ " if estado == "hecho" else "") + self._base)
        self.setStyleSheet(self.ESTILOS[estado] + " border-radius: 14px; padding: 5px 12px; font-weight: 800; font-size: 13px;")


class VentanaFlotante(QDialog):
    """Ventana flotante del Figma (V01 a V04): tarjeta blanca con sombra y botón de cerrar.

    El contenido (``capa``) va dentro de una zona con barra de desplazamiento y los
    botones finales van en ``pie``, que siempre queda visible: así, en pantallas
    bajas (por ejemplo 1366×768) o con muchas cámaras, el botón de confirmar no se
    sale de la pantalla. La ventana se puede arrastrar desde cualquier parte vacía.
    """

    MARGEN = 30

    def __init__(self, parent=None, ancho: int = 480) -> None:
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self._arrastre = None
        self.tarjeta = Tarjeta(relleno=36, espacio=14)
        self.tarjeta.setFixedWidth(ancho)
        sombra = QGraphicsDropShadowEffect(blurRadius=40, xOffset=0, yOffset=12)
        sombra.setColor(QColor(17, 22, 28, 70))
        self.tarjeta.setGraphicsEffect(sombra)
        cerrar = QPushButton()
        cerrar.setIcon(tema.icono("cerrar", tema.TEXTO))
        cerrar.setFlat(True)
        cerrar.setCursor(Qt.PointingHandCursor)
        cerrar.setStyleSheet("border:none; padding:4px; background:transparent;")
        cerrar.setAccessibleName("Cerrar")
        cerrar.clicked.connect(self.reject)
        self.cabecera = QHBoxLayout()  # título opcional a la izquierda y botón de cerrar
        self.cabecera.addStretch()
        self.cabecera.addWidget(cerrar, alignment=Qt.AlignTop)
        self.tarjeta.capa.addLayout(self.cabecera)

        self._cuerpo = QWidget()
        self._cuerpo.setObjectName("cuerpoFlotante")
        self._cuerpo.setStyleSheet("#cuerpoFlotante { background: transparent; }")
        self._capa = QVBoxLayout(self._cuerpo)
        self._capa.setContentsMargins(0, 0, 6, 0)
        self._capa.setSpacing(14)
        self._desplazar = QScrollArea()
        self._desplazar.setWidgetResizable(True)
        self._desplazar.setFrameShape(QFrame.NoFrame)
        self._desplazar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._desplazar.setStyleSheet("QScrollArea { background: transparent; }")
        self._desplazar.viewport().setAutoFillBackground(False)
        self._desplazar.setWidget(self._cuerpo)
        self.tarjeta.capa.addWidget(self._desplazar)
        self.pie = QVBoxLayout()
        self.pie.setSpacing(10)
        self.tarjeta.capa.addLayout(self.pie)

        exterior = QVBoxLayout(self)
        exterior.setSizeConstraint(QLayout.SetFixedSize)  # la ventana crece con su contenido
        exterior.setContentsMargins(self.MARGEN, self.MARGEN, self.MARGEN, self.MARGEN)
        exterior.addWidget(self.tarjeta)
        self._cuerpo.installEventFilter(self)

    @property
    def capa(self) -> QVBoxLayout:
        return self._capa

    # --- alto según la pantalla -------------------------------------------------
    def _pantalla(self):
        ref = self.parentWidget() or self
        return ref.screen() if hasattr(ref, "screen") else QApplication.primaryScreen()

    def ajustar_alto(self) -> None:
        pantalla = self._pantalla() or QApplication.primaryScreen()
        disponible = pantalla.availableGeometry().height() if pantalla else 700
        m = self.tarjeta.capa.contentsMargins()
        otros = (self.cabecera.sizeHint().height() + self.pie.sizeHint().height()
                 + m.top() + m.bottom() + 2 * self.tarjeta.capa.spacing() + 2 * self.MARGEN)
        # el contenido nunca más ancho que la tarjeta (si no, se corta a la derecha)
        self._cuerpo.setFixedWidth(self._desplazar.viewport().width() or
                                   self.tarjeta.width() - m.left() - m.right())
        contenido = self._cuerpo.heightForWidth(self._cuerpo.width()) if self._cuerpo.hasHeightForWidth() \
            else self._cuerpo.sizeHint().height()
        self._desplazar.setFixedHeight(max(120, min(contenido, disponible - otros - 16)))

    def centrar(self) -> None:
        pantalla = self._pantalla() or QApplication.primaryScreen()
        if not pantalla:
            return
        area = pantalla.availableGeometry()
        self.adjustSize()
        x = area.x() + (area.width() - self.width()) // 2
        y = area.y() + max(0, (area.height() - self.height()) // 2)
        self.move(x, y)

    def eventFilter(self, objeto, evento) -> bool:
        if objeto is self._cuerpo and evento.type() == QEvent.LayoutRequest:
            QTimer.singleShot(0, self.ajustar_alto)
        return super().eventFilter(objeto, evento)

    def showEvent(self, evento) -> None:
        self.ajustar_alto()
        super().showEvent(evento)
        QTimer.singleShot(0, self.centrar)

    # --- arrastrar la ventana (no tiene barra de título) ------------------------
    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.LeftButton:
            self._arrastre = evento.globalPos() - self.frameGeometry().topLeft()
        super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento) -> None:
        if self._arrastre is not None and evento.buttons() & Qt.LeftButton:
            self.move(evento.globalPos() - self._arrastre)
        super().mouseMoveEvent(evento)

    def mouseReleaseEvent(self, evento) -> None:
        self._arrastre = None
        super().mouseReleaseEvent(evento)


class Toast(QLabel):
    """Mensaje breve en la parte inferior de la ventana (se oculta solo)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.hide()
        self._timer = QTimer(self, singleShot=True, timeout=self.hide)

    def mostrar(self, mensaje: str, ms: int = 2800) -> None:
        self.setText(mensaje)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 32)
        self.raise_()
        self.show()
        self._timer.start(ms)


class Segmentado(QFrame):
    """Pestañas segmentadas (P02/P03: «De seña a texto o voz» · «De texto o voz a seña»)."""

    cambiado = pyqtSignal(int)

    def __init__(self, opciones: list[tuple[str, str]]) -> None:
        super().__init__()
        self.setObjectName("segmentado")
        capa = QHBoxLayout(self)
        capa.setContentsMargins(4, 4, 4, 4)
        capa.setSpacing(4)
        self.botones: list[QPushButton] = []
        self._iconos = [ic for _e, ic in opciones]
        for i, (etiqueta, icono) in enumerate(opciones):
            b = QPushButton(etiqueta)
            b.setProperty("tipo", "pestana")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(tema.icono(icono, tema.AZUL_MARINO))
            b.clicked.connect(lambda _c, i=i: self.elegir(i))
            capa.addWidget(b)
            self.botones.append(b)
        self.elegir(0, emitir=False)

    def elegir(self, i: int, emitir: bool = True) -> None:
        for j, b in enumerate(self.botones):
            b.setChecked(i == j)
            b.setIcon(tema.icono(self._iconos[j], tema.BLANCO if i == j else tema.AZUL_MARINO))
        if emitir:
            self.cambiado.emit(i)


def vaciar(capa) -> None:
    """Quita y borra todos los elementos de un layout (también los anidados)."""
    while capa.count():
        item = capa.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            vaciar(item.layout())
