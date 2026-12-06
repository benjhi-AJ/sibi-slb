"""Ventana principal (monitor 1): la usa el operador u oyente, con todos los controles.

Izquierda: LSB -> texto y voz (cámara USB, texto reconocido).
Derecha: texto o voz -> LSB. Si hay segundo monitor, las señas salen allí y
este panel solo lo indica; si no, se muestran aquí mismo (RF-33).
La Vista no procesa nada: solo muestra y avisa al Controlador mediante señales.
"""
from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon, QImage, QPixmap, QTextCursor
from PyQt5.QtWidgets import (
    QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton,
    QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

from .ventana_interpretacion import PanelSenas

ICONO = Path(__file__).with_name("icono.png")
MODOS = [("Automático", "auto"), ("Alfabeto y números (MLP)", "estatico"), ("Señas con movimiento (GRU)", "dinamico")]


class VentanaPrincipal(QMainWindow):
    pedir_camaras = pyqtSignal()
    elegir_camara = pyqtSignal(int)
    iniciar_camara = pyqtSignal()
    detener_camara = pyqtSignal()
    cambiar_modo = pyqtSignal(str)
    leer_texto = pyqtSignal(str)
    traducir_texto = pyqtSignal(str)
    usar_microfono = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("SIBI-SLB · Intérprete de Lengua de Señas Boliviana")
        if ICONO.exists():
            self.setWindowIcon(QIcon(str(ICONO)))
        self.resize(1280, 760)

        # Barra de dispositivos (CU-F Configurar cámara y pantallas)
        self.combo_camara = QComboBox()
        self.combo_camara.setMinimumWidth(220)
        self.combo_camara.activated.connect(lambda i: self.elegir_camara.emit(self.combo_camara.itemData(i)))
        btn_buscar = QPushButton("Buscar cámaras")
        btn_buscar.clicked.connect(self.pedir_camaras.emit)
        self.etiqueta_pantalla = QLabel()
        barra = QHBoxLayout()
        barra.addWidget(QLabel("Cámara USB:"))
        barra.addWidget(self.combo_camara)
        barra.addWidget(btn_buscar)
        barra.addStretch()
        barra.addWidget(self.etiqueta_pantalla)

        self.aviso = QLabel(wordWrap=True)
        self.aviso.setStyleSheet("background:#FFF4CE; color:#5C4400; padding:6px; border-radius:4px;")
        self.aviso.hide()

        divisor = QSplitter(Qt.Horizontal)
        divisor.addWidget(self._panel_lsb_a_texto())
        divisor.addWidget(self._panel_texto_a_lsb())
        divisor.setSizes([640, 640])

        central = QWidget()
        capa = QVBoxLayout(central)
        capa.addLayout(barra)
        capa.addWidget(self.aviso)
        capa.addWidget(divisor, stretch=1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Listo")

    # --- construcción -------------------------------------------------
    def _panel_lsb_a_texto(self) -> QWidget:
        caja = QGroupBox("LSB → texto y voz")
        self.vista_camara = QLabel("Cámara detenida", alignment=Qt.AlignCenter)
        self.vista_camara.setMinimumSize(480, 270)
        self.vista_camara.setStyleSheet("background:#111; color:#AAA;")
        self.combo_modo = QComboBox()
        for texto, valor in MODOS:
            self.combo_modo.addItem(texto, valor)
        self.combo_modo.currentIndexChanged.connect(lambda i: self.cambiar_modo.emit(self.combo_modo.itemData(i)))
        self.btn_camara = QPushButton("Iniciar cámara")
        self.btn_camara.setCheckable(True)
        self.btn_camara.toggled.connect(self._alternar_camara)
        self.prediccion = QLabel("—", alignment=Qt.AlignCenter)
        self.prediccion.setStyleSheet("font-size: 28pt; font-weight: bold;")
        self.texto_reconocido = QTextEdit(readOnly=True)
        self.texto_reconocido.setStyleSheet("font-size: 20pt;")
        btn_espacio = QPushButton("Espacio")
        btn_espacio.clicked.connect(lambda: self.agregar_texto(" "))
        btn_borrar = QPushButton("Borrar")
        btn_borrar.clicked.connect(self.texto_reconocido.clear)
        btn_voz = QPushButton("Leer en voz alta")
        btn_voz.clicked.connect(lambda: self.leer_texto.emit(self.texto_reconocido.toPlainText()))

        fila1 = QHBoxLayout()
        fila1.addWidget(QLabel("Modo:"))
        fila1.addWidget(self.combo_modo, stretch=1)
        fila1.addWidget(self.btn_camara)
        fila2 = QHBoxLayout()
        for b in (btn_espacio, btn_borrar, btn_voz):
            fila2.addWidget(b)
        capa = QVBoxLayout(caja)
        capa.addLayout(fila1)
        capa.addWidget(self.vista_camara, stretch=3)
        capa.addWidget(self.prediccion)
        capa.addWidget(self.texto_reconocido, stretch=1)
        capa.addLayout(fila2)
        return caja

    def _panel_texto_a_lsb(self) -> QWidget:
        caja = QGroupBox("Texto o voz → LSB")
        self.entrada = QLineEdit(placeholderText="Escriba una palabra o frase y presione Enter")
        self.entrada.setStyleSheet("font-size: 16pt;")
        self.entrada.returnPressed.connect(self._enviar_texto)
        btn_traducir = QPushButton("Traducir")
        btn_traducir.clicked.connect(self._enviar_texto)
        self.btn_micro = QPushButton("🎤 Hablar")
        self.btn_micro.clicked.connect(self.usar_microfono.emit)
        fila = QHBoxLayout()
        fila.addWidget(self.entrada, stretch=1)
        fila.addWidget(btn_traducir)
        fila.addWidget(self.btn_micro)
        self.panel_senas = PanelSenas(tam_glosa=32)
        self.nota_pantalla2 = QLabel("Las señas se muestran en la pantalla 2 (usuario sordo).",
                                     alignment=Qt.AlignCenter, wordWrap=True)
        self.nota_pantalla2.setStyleSheet("font-size: 14pt; color:#1B5E20;")
        capa = QVBoxLayout(caja)
        capa.addLayout(fila)
        capa.addWidget(self.panel_senas, stretch=1)
        capa.addWidget(self.nota_pantalla2)
        return caja

    # --- acciones -----------------------------------------------------
    def _alternar_camara(self, activa: bool) -> None:
        self.btn_camara.setText("Detener cámara" if activa else "Iniciar cámara")
        (self.iniciar_camara if activa else self.detener_camara).emit()

    def _enviar_texto(self) -> None:
        texto = self.entrada.text().strip()
        if texto:
            self.traducir_texto.emit(texto)

    # --- métodos que llama el Controlador -----------------------------
    def poner_camaras(self, camaras, actual: int) -> None:
        self.combo_camara.clear()
        for c in camaras:
            self.combo_camara.addItem(f"{c.indice}: {c.nombre}", c.indice)
        i = self.combo_camara.findData(actual)
        if i >= 0:
            self.combo_camara.setCurrentIndex(i)
        if not camaras:
            self.combo_camara.addItem("No se encontró ninguna cámara USB", -1)

    def mostrar_camara(self, imagen: QImage) -> None:
        pix = QPixmap.fromImage(imagen).scaled(self.vista_camara.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.vista_camara.setPixmap(pix)

    def camara_detenida(self, mensaje: str = "Cámara detenida") -> None:
        self.btn_camara.blockSignals(True)
        self.btn_camara.setChecked(False)
        self.btn_camara.setText("Iniciar cámara")
        self.btn_camara.blockSignals(False)
        self.vista_camara.clear()
        self.vista_camara.setText(mensaje)

    def mostrar_prediccion(self, texto: str) -> None:
        self.prediccion.setText(texto or "—")

    def agregar_texto(self, texto: str) -> None:
        self.texto_reconocido.moveCursor(QTextCursor.End)
        self.texto_reconocido.insertPlainText(texto)

    def estado_pantallas(self, hay_segunda: bool, nombre: str = "") -> None:
        """Muestra u oculta el aviso de un solo monitor (RF-33)."""
        self.nota_pantalla2.setVisible(hay_segunda)
        self.panel_senas.setVisible(not hay_segunda)
        if hay_segunda:
            self.etiqueta_pantalla.setText(f"Pantalla 2: {nombre} ✔")
            self.aviso.hide()
        else:
            self.etiqueta_pantalla.setText("Pantalla 2: no conectada")
            self.aviso.setText(
                "Solo se detectó un monitor. Las señas se mostrarán en esta ventana. Para usar la pantalla "
                "del usuario sordo, conecte el segundo monitor y elija «Extender» con Windows + P."
            )
            self.aviso.show()

    def mensaje(self, texto: str) -> None:
        self.statusBar().showMessage(texto, 8000)
