"""Ventanas flotantes del Figma (V01 a V04) y del prototipo (cámara y pantallas, confirmaciones)."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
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


class DialogoContrasena(VentanaFlotante):
    """Cambiar la propia contraseña (pide la actual) o, si ``para`` es un nombre, restablecer la de otro usuario.

    ``validar_actual(clave) -> bool`` comprueba la contraseña actual (solo al cambiar la propia).
    """

    MINIMO = 6

    def __init__(self, parent=None, validar_actual=None, para: str | None = None) -> None:
        super().__init__(parent, 480)
        self.validar_actual = validar_actual
        self.cabecera.insertWidget(0, texto(f"Restablecer contraseña" if para else "Cambiar mi contraseña", "subtitulo"))
        if para:
            self.capa.addWidget(texto(f"Nueva contraseña para {para}. Entrégasela en persona; podrá cambiarla "
                                      "después desde «Cambiar mi contraseña».", "secundario"))
        self.actual = QLineEdit(echoMode=QLineEdit.Password)
        self.nueva = QLineEdit(echoMode=QLineEdit.Password, placeholderText=f"Mínimo {self.MINIMO} caracteres")
        self.repetir = QLineEdit(echoMode=QLineEdit.Password)
        if not para:
            self.capa.addLayout(_campo("Contraseña actual", self.actual))
        self.capa.addLayout(_campo("Nueva contraseña", self.nueva))
        self.capa.addLayout(_campo("Repite la nueva contraseña", self.repetir))
        self.error = texto("", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        botones = QHBoxLayout()
        cancelar, guardar = boton("Cancelar", "fantasma"), boton("Guardar", "primario")
        guardar.setDefault(True)
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self._guardar)
        self.repetir.returnPressed.connect(self._guardar)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        self.capa.addLayout(botones)
        (self.nueva if para else self.actual).setFocus()
        self._para = para

    def _guardar(self) -> None:
        for w in (self.actual, self.nueva, self.repetir):
            _marcar(w, False)
        nueva = self.nueva.text()
        if not self._para and not (self.validar_actual and self.validar_actual(self.actual.text())):
            return self._fallo(self.actual, "La contraseña actual no es correcta.")
        if len(nueva) < self.MINIMO:
            return self._fallo(self.nueva, f"La nueva contraseña debe tener al menos {self.MINIMO} caracteres.")
        if nueva != self.repetir.text():
            return self._fallo(self.repetir, "Las dos contraseñas nuevas no coinciden.")
        if not self._para and nueva == self.actual.text():
            return self._fallo(self.nueva, "La nueva contraseña debe ser distinta de la actual.")
        self.accept()

    def _fallo(self, campo: QLineEdit, mensaje: str) -> None:
        _marcar(campo, True)
        self.error.setText(mensaje)
        self.error.show()
        campo.setFocus()

    def contrasena(self) -> str:
        return self.nueva.text()


class DialogoEntrenador(VentanaFlotante):
    """V03 Nuevo usuario (y Editar): entrenador (rol docente) o administrador."""

    def __init__(self, parent=None, datos: dict | None = None, rol_bloqueado: bool = False) -> None:
        super().__init__(parent, 560)
        datos = datos or {}
        self.cabecera.insertWidget(0, texto("Editar usuario" if datos else "Nuevo usuario", "subtitulo"))
        # Rol: se guarda en usuario.id_rol (tabla rol: administrador o docente)
        self.op_docente = boton("Entrenador", "opcion")
        self.op_admin = boton("Administrador", "opcion")
        grupo_rol = QButtonGroup(self)
        fila_rol = QHBoxLayout()
        for b in (self.op_docente, self.op_admin):
            b.setCheckable(True)
            grupo_rol.addButton(b)
            fila_rol.addWidget(b)
        (self.op_admin if datos.get("rol") == "administrador" else self.op_docente).setChecked(True)
        for b in (self.op_docente, self.op_admin):
            b.setEnabled(not rol_bloqueado)
        self.capa.addWidget(texto("ROL", "etiqueta"))
        self.capa.addLayout(fila_rol)
        if rol_bloqueado:
            self.capa.addWidget(texto("No puedes cambiar tu propio rol ni dejar el sistema sin administradores.",
                                      "terciario"))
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
            self.capa.addWidget(texto("La contraseña inicial es su número de CI. El certificado de LSB "
                                      "solo aplica a entrenadores.", "terciario"))
        self.error = texto("", "error")
        self.error.hide()
        self.capa.addWidget(self.error)
        botones = QHBoxLayout()
        cancelar, guardar = boton("Cancelar", "fantasma"), boton("Guardar", "primario")
        cancelar.clicked.connect(self.reject)
        guardar.clicked.connect(self._guardar)
        botones.addWidget(cancelar)
        botones.addWidget(guardar)
        self.capa.addLayout(botones)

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
                "correo": self.correo.text().strip(), "certificado": self.certificado,
                "rol": "administrador" if self.op_admin.isChecked() else "docente"}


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
        self.capa.addLayout(botones)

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
        self.capa.addLayout(botones)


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
        # Todo el contenido va en un área con desplazamiento y GUARDAR queda fijo abajo: en
        # pantallas de 768 px de alto la ventana no cabía y el botón quedaba fuera de alcance.
        cuerpo = QWidget()
        cuerpo.setObjectName("cuerpoDialogo")
        cuerpo.setStyleSheet("#cuerpoDialogo { background: transparent; }")
        c = QVBoxLayout(cuerpo)
        c.setContentsMargins(0, 0, 10, 0)
        c.setSpacing(14)
        self.scroll = QScrollArea()
        self.scroll.setWidget(cuerpo)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.viewport().setAutoFillBackground(False)
        self.capa.addWidget(self.scroll)

        c.addWidget(texto("CÁMARA WEB (USB)", "etiqueta"))
        self.caja_camaras = QVBoxLayout()
        self.caja_camaras.setSpacing(8)
        self.grupo_camaras = QButtonGroup(self)
        c.addLayout(self.caja_camaras)
        buscar = boton("Buscar cámaras de nuevo", "chico", "buscar", tema.TEXTO)
        buscar.clicked.connect(self.buscar_camaras.emit)
        c.addWidget(buscar, alignment=Qt.AlignLeft)
        c.addWidget(texto("Se listan las cámaras que Windows reconoce. Si se desconecta la cámara elegida, "
                          "la traducción se pausa y se avisa al operador.", "terciario"))
        self.titulo_pantallas = texto("PANTALLAS DETECTADAS", "etiqueta")
        c.addWidget(self.titulo_pantallas)
        fila = QHBoxLayout()
        self.monitor1 = self._monitor("1", "Principal · operador")
        self.monitor2 = self._monitor("2", "Extendida · usuario sordo")
        fila.addWidget(self.monitor1)
        fila.addWidget(self.monitor2)
        c.addLayout(fila)
        c.addWidget(texto("MOSTRAR LAS SEÑAS EN", "etiqueta"))
        self.op_p2 = boton("Pantalla 2 · completa", "opcion")
        self.op_principal = boton("Ventana principal", "opcion")
        grupo = QButtonGroup(self)
        fila2 = QHBoxLayout()
        for b in (self.op_p2, self.op_principal):
            b.setCheckable(True)
            grupo.addButton(b)
            fila2.addWidget(b)
        c.addLayout(fila2)
        self.aviso = texto("Solo se detectó un monitor. Las señas se mostrarán en el panel derecho de la ventana "
                           "principal. Para usar la segunda pantalla, conéctela y elija «Extender» en Windows "
                           "(tecla Windows + P); luego pulse «Detectar de nuevo».", "aviso")
        c.addWidget(self.aviso)
        fila3 = QHBoxLayout()
        detectar = boton("Detectar de nuevo", "chico", "pantalla", tema.TEXTO)
        detectar.clicked.connect(self.detectar_pantallas.emit)
        identificar = boton("Identificar pantallas", "chico", "pantalla", tema.TEXTO)
        identificar.clicked.connect(self._identificar)
        fila3.addWidget(detectar)
        fila3.addWidget(identificar)
        fila3.addStretch()
        c.addLayout(fila3)
        c.addStretch()
        guardar = boton("GUARDAR", "primario")
        guardar.clicked.connect(self.accept)
        guardar.setDefault(True)  # Enter también guarda
        self.capa.addWidget(guardar)
        self._pantallas = []

    def _monitor(self, numero: str, detalle: str) -> QLabel:
        lbl = QLabel(f"<div style='font-size:24px;font-weight:700'>{numero}</div><div>{detalle}</div>")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setMinimumHeight(72)
        return lbl

    def showEvent(self, evento) -> None:  # noqa: N802 (nombre de Qt)
        super().showEvent(evento)
        QTimer.singleShot(0, self._ajustar_a_pantalla)

    def _ajustar_a_pantalla(self) -> None:
        """Limita el alto al de la pantalla (lo demás se desplaza) y centra la ventana."""
        pantalla = (self.windowHandle().screen() if self.windowHandle() else None) or QApplication.primaryScreen()
        zona = pantalla.availableGeometry()
        contenido = self.scroll.widget().sizeHint().height()
        self.scroll.setFixedHeight(contenido)
        # Se mide la tarjeta: Qt recorta la ventana al tamaño de la pantalla y su alto engaña.
        m = self.layout().contentsMargins()
        sobra = self.tarjeta.sizeHint().height() + m.top() + m.bottom() - zona.height()
        if sobra > 0:
            self.scroll.setFixedHeight(max(120, contenido - sobra))
            self.adjustSize()
        x = zona.x() + max(0, (zona.width() - self.width()) // 2)
        y = zona.y() + max(0, (zona.height() - self.height()) // 2)
        self.move(x, y)

    def poner_camaras(self, camaras, actual: int) -> None:
        if self.isVisible():  # al volver a buscar cámaras cambia el alto
            QTimer.singleShot(0, self._ajustar_a_pantalla)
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
