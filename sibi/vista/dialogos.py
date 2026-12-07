"""Ventanas flotantes del Figma (V01 a V04) y del prototipo (cámara y pantallas, confirmaciones)."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from . import tema
from .componentes import CirculoIcono, VentanaFlotante, boton, texto


def _campo(titulo: str, widget: QWidget) -> QVBoxLayout:
    capa = QVBoxLayout()
    capa.setSpacing(6)
    lbl = texto(titulo, ajustar=False)
    lbl.setStyleSheet("font-weight: 800; font-size: 13px;")
    lbl.setBuddy(widget)
    capa.addWidget(lbl)
    capa.addWidget(widget)
    return capa


def _marcar(widget: QWidget, invalido: bool) -> None:
    widget.setProperty("invalido", "true" if invalido else "false")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class DialogoAcceso(VentanaFlotante):
    """V01 Acceso docente · V02 Acceso de administrador.

    ``validar(usuario, contrasena)`` devuelve el usuario o lanza ValueError.
    """

    def __init__(self, rol: str, validar, parent=None) -> None:
        super().__init__(parent, 480)
        self.validar, self.usuario = validar, None
        admin = rol == "administrador"
        icono = CirculoIcono("escudo" if admin else "candado", tema.AZUL_SUAVE if admin else tema.NARANJA_SUAVE,
                             tema.AZUL_MARINO if admin else tema.NARANJA)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(icono)
        fila.addStretch()
        self.capa.addLayout(fila)
        self.capa.addWidget(texto("Acceso de administrador" if admin else "Acceso docente", "subtitulo", alinear=Qt.AlignCenter))
        self.capa.addWidget(texto(
            "La misma ventana de acceso, pero solo entra quien tiene el rol de administrador" if admin
            else "Solo docentes acreditados en LSB pueden entrenar señas", "secundario", alinear=Qt.AlignCenter))
        self.campo_usuario = QLineEdit(placeholderText="usuario o correo institucional")
        self.campo_clave = QLineEdit(echoMode=QLineEdit.Password)
        self.capa.addLayout(_campo("Usuario o correo institucional", self.campo_usuario))
        self.capa.addLayout(_campo("Contraseña", self.campo_clave))
        self.error = texto("", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        ingresar = boton("INGRESAR", "primario")
        ingresar.setDefault(True)
        ingresar.clicked.connect(self._ingresar)
        cancelar = boton("Cancelar", "fantasma")
        cancelar.clicked.connect(self.reject)
        self.campo_clave.returnPressed.connect(self._ingresar)
        self.capa.addWidget(ingresar)
        self.capa.addWidget(cancelar)
        self.capa.addWidget(texto(
            "Si entras con una cuenta docente, verás: «Esta cuenta no tiene rol de administrador»." if admin
            else "¿Olvidaste tu contraseña? Pide ayuda al administrador del instituto.", "terciario", alinear=Qt.AlignCenter))
        self.campo_usuario.setFocus()

    def _ingresar(self) -> None:
        u, c = self.campo_usuario.text().strip(), self.campo_clave.text()
        _marcar(self.campo_usuario, not u)
        _marcar(self.campo_clave, not c)
        if not u or not c:
            self._mostrar_error("Completa tu usuario y contraseña.")
            return
        try:
            self.usuario = self.validar(u, c)
        except ValueError as e:
            self._mostrar_error(str(e))
            return
        self.accept()

    def _mostrar_error(self, mensaje: str) -> None:
        self.error.setText(mensaje)
        self.error.show()


class DialogoEntrenador(VentanaFlotante):
    """V03 Nuevo entrenador (y Editar)."""

    def __init__(self, parent=None, datos: dict | None = None) -> None:
        super().__init__(parent, 560)
        datos = datos or {}
        self.cabecera.insertWidget(0, texto("Editar entrenador" if datos else "Nuevo entrenador", "subtitulo"))
        self.nombre = QLineEdit(datos.get("nombres", ""), placeholderText="Nombre y apellidos")
        self.ci = QLineEdit(datos.get("ci", ""), placeholderText="Número de CI")
        vence = datos.get("vence", "")
        self.vence = QLineEdit(f"{vence[5:7]}/{vence[:4]}" if vence else "", placeholderText="MM/AAAA")
        self.vence.setInputMask("99/9999;_")
        self.correo = QLineEdit(datos.get("correo", ""), placeholderText="nombre@instituto.edu.bo")
        self.certificado = datos.get("certificado", "")
        self.capa.addLayout(_campo("Nombre completo", self.nombre))
        fila = QHBoxLayout()
        fila.addLayout(_campo("CI", self.ci))
        fila.addLayout(_campo("Vigencia del certificado", self.vence))
        self.capa.addLayout(fila)
        self.capa.addLayout(_campo("Correo institucional", self.correo))
        self.adjuntar = QPushButton()
        self.adjuntar.setIcon(tema.icono("clip", tema.AZUL_MARINO))
        self.adjuntar.setCursor(Qt.PointingHandCursor)
        self.adjuntar.setStyleSheet(f"border: 2px dashed {tema.AZUL}; border-radius: 10px; color: {tema.AZUL_MARINO}; "
                                    f"background: {tema.FONDO_SUTIL}; padding: 12px; font-weight: 700;")
        self.adjuntar.clicked.connect(self._elegir_certificado)
        self._mostrar_certificado()
        self.capa.addLayout(_campo("Certificado de LSB", self.adjuntar))
        if not datos:
            self.capa.addWidget(texto("La contraseña inicial del entrenador es su número de CI.", "terciario"))
        self.error = texto("", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        botones = QHBoxLayout()
        cancelar, guardar = boton("Cancelar", "fantasma"), boton("Guardar", "primario")
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self._guardar)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        self.pie.addLayout(botones)

    def _mostrar_certificado(self) -> None:
        from pathlib import Path

        self.adjuntar.setText(f"Certificado de LSB · {Path(self.certificado).name}" if self.certificado
                              else "Adjuntar certificado (PDF o imagen)")

    def _elegir_certificado(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Certificado de LSB", "", "Documentos (*.pdf *.jpg *.jpeg *.png)")
        if ruta:
            self.certificado = ruta
            self._mostrar_certificado()

    def _guardar(self) -> None:
        faltan = not self.nombre.text().strip() or not self.ci.text().strip()
        _marcar(self.nombre, not self.nombre.text().strip())
        _marcar(self.ci, not self.ci.text().strip())
        if faltan:
            self.error.setText("Completa el nombre y el CI.")
            self.error.show()
            return
        self.accept()

    def datos(self) -> dict:
        mm_aaaa = self.vence.text().replace("_", "")
        vence = f"{mm_aaaa[3:7]}-{mm_aaaa[:2]}" if len(mm_aaaa) == 7 else ""
        return {"nombres": self.nombre.text().strip(), "ci": self.ci.text().strip(), "vence": vence,
                "correo": self.correo.text().strip(), "certificado": self.certificado}


class DialogoEliminarSena(VentanaFlotante):
    """V04 Eliminar seña (confirmación con motivo obligatorio)."""

    def __init__(self, glosa: str, tipo: str, muestras: int, parent=None) -> None:
        super().__init__(parent, 520)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(CirculoIcono("alerta", tema.ERROR_SUAVE, tema.ERROR, 72, 32))
        fila.addStretch()
        self.capa.addLayout(fila)
        titulo = texto(f"¿Eliminar la seña «{glosa}»?", "subtitulo", alinear=Qt.AlignCenter)
        titulo.setStyleSheet(f"color: {tema.ERROR};")
        self.capa.addWidget(titulo)
        modelo = "MLP" if tipo == "Estática" else "GRU"
        for linea in (
            "Deja de reconocerse y sale del vocabulario de inmediato.",
            f"Se quita su clase del modelo {modelo} al reentrenar y se verifica que las demás señas no bajen más de 3 pp.",
            f"Sus {muestras} muestras se archivan 30 días; en ese plazo se puede restaurar. Después se borran definitivamente.",
        ):
            self.capa.addWidget(texto("• " + linea, "secundario"))
        self.motivo = QLineEdit(placeholderText="Ej.: la seña se registró con la forma incorrecta")
        self.capa.addLayout(_campo("Motivo (obligatorio, queda en la bitácora)", self.motivo))
        self.error = texto("Escribe el motivo de la eliminación.", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        botones = QHBoxLayout()
        cancelar, eliminar = boton("Cancelar", "fantasma"), boton("Eliminar", "peligro")
        cancelar.clicked.connect(self.reject)
        eliminar.clicked.connect(self._eliminar)
        botones.addWidget(cancelar)
        botones.addWidget(eliminar)
        self.pie.addLayout(botones)

    def _eliminar(self) -> None:
        if not self.motivo.text().strip():
            _marcar(self.motivo, True)
            self.error.show()
            return
        self.accept()


class DialogoConfirmar(VentanaFlotante):
    """Confirmación simple (por ejemplo, desactivar a un entrenador)."""

    def __init__(self, titulo: str, detalle: str, accion: str, parent=None, peligro: bool = True) -> None:
        super().__init__(parent, 460)
        self.cabecera.insertWidget(0, texto(titulo, "subtitulo"))
        self.capa.addWidget(texto(detalle, "secundario"))
        botones = QHBoxLayout()
        cancelar, ok = boton("Cancelar", "fantasma"), boton(accion, "peligro" if peligro else "primario")
        cancelar.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        botones.addWidget(cancelar)
        botones.addWidget(ok)
        self.pie.addLayout(botones)


class DialogoModificarSena(VentanaFlotante):
    """Modificar una seña: corregir datos (renombrar) o volver a capturarla."""

    CORREGIR, RECAPTURAR = 1, 2

    def __init__(self, glosa: str, muestras: int, version: int, parent=None) -> None:
        super().__init__(parent, 520)
        self.opcion = 0
        self.cabecera.insertWidget(0, texto(f"Modificar «{glosa}»", "subtitulo"))
        self.glosa = QLineEdit(glosa)
        corregir = boton("Corregir datos", "opcion")
        corregir.clicked.connect(lambda: self._elegir(self.CORREGIR))
        self.capa.addWidget(corregir)
        self.capa.addWidget(texto("Cambiar la glosa. No se reentrena.", "terciario"))
        self.capa.addLayout(_campo("Glosa", self.glosa))
        recapturar = boton("La seña cambió de forma", "opcion")
        recapturar.clicked.connect(lambda: self._elegir(self.RECAPTURAR))
        self.capa.addWidget(recapturar)
        self.capa.addWidget(texto(
            f"Se archivan las {muestras} muestras actuales (v{version}) y se captura el protocolo completo de nuevo. "
            "Hasta aprobar la versión nueva, el sistema sigue usando la actual.", "terciario"))
        cancelar = boton("Cancelar", "fantasma")
        cancelar.clicked.connect(self.reject)
        self.capa.addWidget(cancelar)

    def _elegir(self, opcion: int) -> None:
        self.opcion = opcion
        self.accept()


class DialogoCamaraPantallas(VentanaFlotante):
    """Cámara y pantallas (CU-F, RF-31 a RF-34): elegir cámara USB y dónde se ven las señas."""

    buscar_camaras = pyqtSignal()
    detectar_pantallas = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent, 600)
        self.cabecera.insertWidget(0, texto("Cámara y pantallas", "subtitulo"))
        self.capa.addWidget(texto("CÁMARA WEB (USB)", "etiqueta"))
        self.caja_camaras = QVBoxLayout()
        self.grupo_camaras = QButtonGroup(self)
        self.capa.addLayout(self.caja_camaras)
        buscar = boton("Buscar cámaras de nuevo", "chico", "buscar", tema.TEXTO)
        buscar.clicked.connect(self.buscar_camaras.emit)
        self.capa.addWidget(buscar, alignment=Qt.AlignLeft)
        self.capa.addWidget(texto("Se listan las cámaras que Windows reconoce. Si se desconecta la cámara elegida, "
                                  "la traducción se pausa y se avisa al operador.", "terciario"))
        self.titulo_pantallas = texto("PANTALLAS DETECTADAS", "etiqueta")
        self.capa.addWidget(self.titulo_pantallas)
        fila = QHBoxLayout()
        self.monitor1 = self._monitor("1", "Principal · operador")
        self.monitor2 = self._monitor("2", "Extendida · usuario sordo")
        fila.addWidget(self.monitor1)
        fila.addWidget(self.monitor2)
        self.capa.addLayout(fila)
        self.capa.addWidget(texto("MOSTRAR LAS SEÑAS EN", "etiqueta"))
        self.op_p2 = boton("Pantalla 2 · completa", "opcion")
        self.op_principal = boton("Ventana principal", "opcion")
        grupo = QButtonGroup(self)
        fila2 = QHBoxLayout()
        for b in (self.op_p2, self.op_principal):
            b.setCheckable(True)
            grupo.addButton(b)
            fila2.addWidget(b)
        self.capa.addLayout(fila2)
        self.aviso = texto("Solo se detectó un monitor. Las señas se mostrarán en el panel derecho de la ventana "
                           "principal. Para usar la segunda pantalla, conéctela y elija «Extender» en Windows "
                           "(tecla Windows + P); luego pulse «Detectar de nuevo».", "aviso")
        self.capa.addWidget(self.aviso)
        fila3 = QHBoxLayout()
        detectar = boton("Detectar de nuevo", "chico", "pantalla", tema.TEXTO)
        detectar.clicked.connect(self.detectar_pantallas.emit)
        identificar = boton("Identificar pantallas", "chico", "pantalla", tema.TEXTO)
        identificar.clicked.connect(self._identificar)
        fila3.addWidget(detectar)
        fila3.addWidget(identificar)
        fila3.addStretch()
        self.capa.addLayout(fila3)
        guardar = boton("GUARDAR", "primario")
        guardar.clicked.connect(self.accept)
        self.pie.addWidget(guardar)  # siempre visible, aunque haya muchas cámaras
        self._pantallas = []

    def _monitor(self, numero: str, detalle: str) -> QLabel:
        lbl = QLabel(f"<div style='font-size:28px;font-weight:700'>{numero}</div><div>{detalle}</div>")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setMinimumHeight(96)
        return lbl

    def poner_camaras(self, camaras, actual: int) -> None:
        while self.caja_camaras.count():
            w = self.caja_camaras.takeAt(0).widget()
            if w:
                self.grupo_camaras.removeButton(w)
                w.deleteLater()
        if not camaras:
            self.caja_camaras.addWidget(texto("No se encontró ninguna cámara USB. Conéctela y pulse «Buscar».", "aviso"))
            return
        for c in camaras:
            b = boton(f"{c.nombre}\nÍndice {c.indice} · 30 fps", "opcion")
            b.setCheckable(True)
            b.setChecked(c.indice == actual)
            b.setProperty("indice", c.indice)
            self.grupo_camaras.addButton(b)
            self.caja_camaras.addWidget(b)

    def camara_elegida(self) -> int | None:
        b = self.grupo_camaras.checkedButton()
        return b.property("indice") if b else None

    def poner_pantallas(self, pantallas, segunda, mostrar_en_p2: bool) -> None:
        self._pantallas = pantallas
        hay = segunda is not None
        self.titulo_pantallas.setText(f"PANTALLAS DETECTADAS · {len(pantallas)}")
        activo = f"background:{tema.AZUL_SUAVE}; color:{tema.AZUL_MARINO}; border: 2px solid {tema.AZUL}; border-radius: 12px;"
        inactivo = f"background:{tema.FONDO}; color:{tema.TEXTO_3}; border: 2px dashed {tema.BORDE_FUERTE}; border-radius: 12px;"
        self.monitor1.setStyleSheet(activo)
        self.monitor2.setStyleSheet(activo if hay else inactivo)
        self.monitor2.setText("<div style='font-size:28px;font-weight:700'>2</div><div>"
                              + ("Extendida · usuario sordo" if hay else "No conectada") + "</div>")
        self.op_p2.setEnabled(hay)
        (self.op_p2 if hay and mostrar_en_p2 else self.op_principal).setChecked(True)
        self.aviso.setVisible(not hay)

    def mostrar_en_p2(self) -> bool:
        return self.op_p2.isChecked()

    def _identificar(self) -> None:
        """Muestra un número grande en cada monitor durante 2 segundos."""
        for i, pantalla in enumerate(self._pantallas, start=1):
            etiqueta = QLabel(str(i))
            etiqueta.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
            etiqueta.setAlignment(Qt.AlignCenter)
            etiqueta.setStyleSheet(f"background:{tema.AZUL_MARINO}; color:white; font-size:160px; font-weight:700;")
            g = pantalla.geometry()
            etiqueta.setGeometry(g.x() + g.width() // 2 - 150, g.y() + g.height() // 2 - 150, 300, 300)
            etiqueta.show()
            QTimer.singleShot(2000, etiqueta.close)
            setattr(self, f"_id{i}", etiqueta)


class DialogoVideoSena(VentanaFlotante):
    """Agregar o editar el video de una seña (RF-14): palabra, sinónimos y archivo."""

    grabar = pyqtSignal()

    def __init__(self, parent=None, glosa: str = "", sinonimos: str = "", ruta: str = "", editar: bool = False) -> None:
        super().__init__(parent, 560)
        self.cabecera.insertWidget(0, texto("Editar video de seña" if editar else "Nuevo video de seña", "subtitulo"))
        self.glosa = QLineEdit(glosa, placeholderText="Ej.: GRACIAS o POR FAVOR")
        self.glosa.setReadOnly(editar)
        self.sinonimos = QLineEdit(sinonimos, placeholderText="Ej.: muchas gracias, te agradezco")
        self.capa.addLayout(_campo("Palabra o frase (glosa)", self.glosa))
        self.capa.addLayout(_campo("Sinónimos (separados por coma, opcional)", self.sinonimos))
        self.ruta = ruta
        if not editar:
            self.archivo = QPushButton()
            self.archivo.setIcon(tema.icono("clip", tema.AZUL_MARINO))
            self.archivo.setCursor(Qt.PointingHandCursor)
            self.archivo.setStyleSheet(f"border: 2px dashed {tema.AZUL}; border-radius: 10px; color: {tema.AZUL_MARINO}; "
                                       f"background: {tema.FONDO_SUTIL}; padding: 12px; font-weight: 700;")
            self.archivo.clicked.connect(self._elegir)
            fila = QHBoxLayout()
            fila.addWidget(self.archivo, stretch=1)
            camara = boton("Grabar", "secundario", "camara")
            camara.clicked.connect(self.grabar.emit)
            fila.addWidget(camara)
            titulo = texto("Video de la seña", ajustar=False)
            titulo.setStyleSheet("font-weight: 800; font-size: 13px;")
            self.capa.addWidget(titulo)
            self.capa.addLayout(fila)
            self._mostrar_archivo()
        self.capa.addWidget(texto("Los sinónimos permiten que «muchas gracias» o «te agradezco» muestren el mismo video. "
                                  "Las palabras sin video se deletrean con el alfabeto manual.", "terciario"))
        self.error = texto("", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        botones = QHBoxLayout()
        cancelar, guardar = boton("Cancelar", "fantasma"), boton("Guardar", "primario")
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self._guardar)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        self.pie.addLayout(botones)

    def poner_ruta(self, ruta: str) -> None:
        self.ruta = ruta
        self._mostrar_archivo(grabado=True)

    def _mostrar_archivo(self, grabado: bool = False) -> None:
        from pathlib import Path

        if self.ruta:
            self.archivo.setText("✓ Video grabado con la cámara" if grabado else f"✓ {Path(self.ruta).name}")
        else:
            self.archivo.setText("Elegir archivo…")

    def _elegir(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Video de la seña", "", "Videos (*.mp4 *.avi *.mov *.mkv *.webm)")
        if ruta:
            self.ruta = ruta
            self._mostrar_archivo()

    def _guardar(self) -> None:
        falta = not self.glosa.text().strip()
        _marcar(self.glosa, falta)
        if falta:
            self.error.setText("Escriba la palabra o frase de la seña.")
        elif not self.ruta:
            self.error.setText("Elija un archivo de video o grábelo con la cámara.")
        else:
            self.accept()
            return
        self.error.show()


class DialogoGrabarVideo(VentanaFlotante):
    """Graba con la cámara USB el video de una seña: cuenta 3-2-1 y graba unos segundos."""

    pedir_grabacion = pyqtSignal(float)

    def __init__(self, parent=None, glosa: str = "") -> None:
        super().__init__(parent, 640)
        from PyQt5.QtWidgets import QComboBox, QProgressBar

        from .componentes import VistaVideo

        self.cabecera.insertWidget(0, texto(f"Grabar seña {glosa}".strip(), "subtitulo"))
        self.video = VistaVideo("Abriendo la cámara…", tema.FONDO_CAMARA, 12)
        self.video.setMinimumSize(560, 315)
        self.capa.addWidget(self.video)
        self.estado = texto("Colóquese frente a la cámara con el cuerpo y las manos visibles. Pulse GRABAR: "
                            "habrá una cuenta 3, 2, 1 y luego se graba.", "secundario")
        self.capa.addWidget(self.estado)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(8)
        self.barra.hide()
        self.capa.addWidget(self.barra)
        fila = QHBoxLayout()
        fila.addWidget(texto("Duración:", ajustar=False))
        self.duracion = QComboBox()
        for s in (2, 3, 4, 5, 6):
            self.duracion.addItem(f"{s} segundos", s)
        self.duracion.setCurrentIndex(1)
        fila.addWidget(self.duracion)
        fila.addStretch()
        self.capa.addLayout(fila)
        botones = QHBoxLayout()
        self.cancelar = boton("Cancelar", "fantasma")
        self.btn_grabar = boton("GRABAR", "acento", "camara")
        self.usar = boton("Usar este video", "primario")
        self.usar.hide()
        self.cancelar.clicked.connect(self.reject)
        self.btn_grabar.clicked.connect(self._grabar)
        self.usar.clicked.connect(self.accept)
        for b in (self.cancelar, self.btn_grabar, self.usar):
            botones.addWidget(b)
        self.pie.addLayout(botones)
        self.ruta = ""

    def _grabar(self) -> None:
        self.btn_grabar.setEnabled(False)
        self.usar.hide()
        self.ruta = ""
        self.pedir_grabacion.emit(float(self.duracion.currentData()))

    def cuenta(self, n: int) -> None:
        if n > 0:
            self.estado.setText(f"Prepárese… {n}")
        else:
            self.estado.setText("● Grabando: haga la seña ahora")
            self.barra.setValue(0)
            self.barra.show()

    def progreso(self, p: float) -> None:
        self.barra.setValue(int(p * 100))

    def grabado(self, ruta: str) -> None:
        self.ruta = ruta
        self.barra.hide()
        self.estado.setText("Listo. Si salió bien pulse «Usar este video»; si no, vuelva a grabar.")
        self.btn_grabar.setText("Repetir")
        self.btn_grabar.setEnabled(True)
        self.usar.show()

    def fallo(self, mensaje: str) -> None:
        self.estado.setText(mensaje)
        self.btn_grabar.setEnabled(True)
