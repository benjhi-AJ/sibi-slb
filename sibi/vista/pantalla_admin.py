"""P08 · Gestión de entrenadores · P09 · Señas entrenadas · P10 · Versiones de modelos y bitácora."""
from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLineEdit, QPushButton, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import tema
from .componentes import Insignia, Tarjeta, boton, texto

ESTADO_TEXTO = {"activa": "Activa", "inactiva": "Inactiva", "en_revision": "En revisión",
                "rechazada": "Rechazada", "archivada": "Archivada"}


def _tabla(columnas: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels([c.upper() for c in columnas])
    t.verticalHeader().hide()
    t.setShowGrid(False)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setFocusPolicy(Qt.NoFocus)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setDefaultSectionSize(56)
    return t


def _celda(tabla: QTableWidget, fila: int, col: int, valor: str, negrita: bool = False) -> None:
    item = QTableWidgetItem(valor)
    if negrita:
        f = item.font()
        f.setBold(True)
        item.setFont(f)
    tabla.setItem(fila, col, item)


def _widget_celda(*widgets) -> QWidget:
    w = QWidget()
    c = QHBoxLayout(w)
    c.setContentsMargins(4, 4, 4, 4)
    c.setSpacing(6)
    for x in widgets:
        c.addWidget(x)
    c.addStretch()
    return w


class PantallaAdmin(QWidget):
    inicio = pyqtSignal()
    cerrar_sesion = pyqtSignal()
    nuevo_entrenador = pyqtSignal()
    editar_entrenador = pyqtSignal(int)
    alternar_entrenador = pyqtSignal(int)
    cambiar_contrasena = pyqtSignal()
    restablecer_contrasena = pyqtSignal(int)
    modificar_sena = pyqtSignal(dict)
    eliminar_sena = pyqtSignal(dict)
    alternar_sena = pyqtSignal(dict)
    restaurar_modelo = pyqtSignal(str)

    SECCIONES = [("Usuarios", "usuarios"), ("Señas entrenadas", "mano"),
                 ("Versiones de modelos", "capas"), ("Bitácora", "historial")]

    def __init__(self) -> None:
        super().__init__()
        self._entrenadores: list = []
        # --- menú lateral
        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setStyleSheet(f"#lateral {{ background:{tema.BLANCO}; border-right: 1px solid {tema.BORDE}; }}")
        lateral.setFixedWidth(230)
        lc = QVBoxLayout(lateral)
        lc.setContentsMargins(16, 20, 16, 20)
        inicio = boton("Inicio", "fantasma", "volver", tema.TEXTO)
        inicio.clicked.connect(self.inicio.emit)
        lc.addWidget(inicio)
        lc.addSpacing(12)
        self.menu: list[QPushButton] = []
        for i, (nombre, icono) in enumerate(self.SECCIONES):
            b = QPushButton(nombre)
            b.setProperty("tipo", "menu")
            b.setCheckable(True)
            b.setIcon(tema.icono(icono, tema.AZUL_MARINO))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c, i=i: self.ir(i))
            lc.addWidget(b)
            self.menu.append(b)
        lc.addStretch()
        sesion = QFrame()
        sesion.setObjectName("sesion")
        sesion.setStyleSheet(f"#sesion {{ background:{tema.FONDO}; border-radius: 12px; }}")
        sc = QVBoxLayout(sesion)
        self.rol = texto("Administrador", ajustar=False)
        self.rol.setStyleSheet(f"color:{tema.AZUL_MARINO}; font-weight: 800;")
        clave = boton("Cambiar mi contraseña", "chico", "candado", tema.TEXTO)
        clave.clicked.connect(self.cambiar_contrasena.emit)
        salir = boton("Cerrar sesión", "chico", "salir", tema.TEXTO)
        salir.clicked.connect(self.cerrar_sesion.emit)
        sc.addWidget(self.rol)
        sc.addWidget(clave)
        sc.addWidget(salir)
        lc.addWidget(sesion)

        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_entrenadores())
        self.paginas.addWidget(self._pagina_senas())
        self.paginas.addWidget(self._pagina_versiones())
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        capa.addWidget(lateral)
        capa.addWidget(self.paginas, stretch=1)

    def _contenedor(self) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        c = QVBoxLayout(w)
        c.setContentsMargins(32, 24, 32, 24)
        c.setSpacing(14)
        return w, c

    # --- P08 ------------------------------------------------------------
    def _pagina_entrenadores(self) -> QWidget:
        w, c = self._contenedor()
        cab = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(texto("Gestión de usuarios", "titulo"))
        col.addWidget(texto("Entrenadores acreditados en LSB y administradores del sistema", "secundario"))
        cab.addLayout(col, stretch=1)
        nuevo = boton("+ Nuevo usuario", "primario")
        nuevo.clicked.connect(self.nuevo_entrenador.emit)
        cab.addWidget(nuevo, alignment=Qt.AlignTop)
        c.addLayout(cab)
        self.buscar = QLineEdit(placeholderText="Buscar por nombre, CI o rol…")
        self.buscar.addAction(tema.icono("buscar", tema.TEXTO_3), QLineEdit.LeadingPosition)
        self.buscar.textChanged.connect(lambda _t: self._pintar_entrenadores())
        c.addWidget(self.buscar)
        self.tabla_entrenadores = _tabla(["Nombre", "Rol", "CI", "Certificación LSB", "Estado", "Acciones"])
        self.tabla_entrenadores.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.tabla_entrenadores.setColumnWidth(5, 340)
        c.addWidget(self.tabla_entrenadores, stretch=1)
        self.vacio_entrenadores = texto("No hay usuarios que coincidan con la búsqueda.", "secundario")
        c.addWidget(self.vacio_entrenadores)
        c.addWidget(texto("Al crear o editar un usuario se elige su rol (Entrenador o Administrador) y se registran: "
                          "nombre, CI, correo institucional y, para entrenadores, el certificado de LSB. «Desactivar» "
                          "no borra al usuario: solo le quita el acceso. Siempre debe quedar al menos un administrador "
                          "activo.", "terciario"))
        return w

    def poner_entrenadores(self, usuarios: list) -> None:
        self._entrenadores = usuarios
        self._pintar_entrenadores()

    def _pintar_entrenadores(self) -> None:
        q = self.buscar.text().strip().lower()
        def rol(u) -> str:
            return "Administrador" if u.rol == "administrador" else "Entrenador"

        filas = [u for u in self._entrenadores
                 if not q or q in u.nombres.lower() or q in u.ci.lower() or q in rol(u).lower()]
        # administradores primero, luego por nombre
        filas.sort(key=lambda u: (u.rol != "administrador", u.nombres.lower()))
        t = self.tabla_entrenadores
        t.setRowCount(len(filas))
        for i, u in enumerate(filas):
            _celda(t, i, 0, u.nombres, True)
            _celda(t, i, 1, rol(u), u.rol == "administrador")
            _celda(t, i, 2, u.ci)
            _celda(t, i, 3, u.certificacion if u.rol != "administrador" or u.vence else "No aplica")
            t.setCellWidget(i, 4, _widget_celda(Insignia("Activo" if u.activo else "Inactivo")))
            editar = boton("Editar", "chico")
            editar.clicked.connect(lambda _c, id_=u.id: self.editar_entrenador.emit(id_))
            alternar = boton("Desactivar" if u.activo else "Activar", "chico")
            alternar.clicked.connect(lambda _c, id_=u.id: self.alternar_entrenador.emit(id_))
            clave = boton("Contraseña", "chico")
            clave.setToolTip("Restablecer la contraseña de este usuario")
            clave.clicked.connect(lambda _c, id_=u.id: self.restablecer_contrasena.emit(id_))
            t.setCellWidget(i, 5, _widget_celda(editar, alternar, clave))
        self.vacio_entrenadores.setVisible(not filas)

    # --- P09 ------------------------------------------------------------
    def _pagina_senas(self) -> QWidget:
        w, c = self._contenedor()
        c.addWidget(texto("Señas entrenadas", "titulo"))
        self.resumen_senas = texto("", "secundario")
        c.addWidget(self.resumen_senas)
        self.tabla_senas = _tabla(["Seña", "Tipo", "Muestras", "Personas", "Versión", "Estado", "Acciones"])
        self.tabla_senas.horizontalHeader().setSectionResizeMode(6, QHeaderView.Fixed)
        self.tabla_senas.setColumnWidth(6, 330)
        c.addWidget(self.tabla_senas, stretch=1)
        for nota in ("Desactivar: la seña deja de reconocerse y de aparecer en el vocabulario al instante, sin borrar datos.",
                     "Eliminar: además se quita del modelo al reentrenar; sus muestras se guardan en datos\\archivo y se pueden restaurar a mano.",
                     "Modificar: corrige sus datos o, si la seña cambió de forma, vuelve a capturarla como una versión nueva."):
            c.addWidget(texto(nota, "terciario"))
        return w

    def poner_senas(self, senas: list[dict]) -> None:
        senas = [s for s in senas if s["estado"] != "archivada"]
        est = sum(s["tipo"] == "Estática" for s in senas)
        self.resumen_senas.setText(f"{len(senas)} señas: {est} estáticas (alfabeto y números) y {len(senas) - est} con movimiento")
        t = self.tabla_senas
        t.setRowCount(len(senas))
        for i, s in enumerate(senas):
            _celda(t, i, 0, s["glosa"], True)
            _celda(t, i, 1, s["tipo"])
            _celda(t, i, 2, str(s["muestras"]))
            personas = s["personas"]
            _celda(t, i, 3, f"{personas}" + ("  (mínimo 5)" if personas < 5 else ""))
            _celda(t, i, 4, f"v{s['version']}")
            t.setCellWidget(i, 5, _widget_celda(Insignia(ESTADO_TEXTO.get(s["estado"], s["estado"]))))
            modificar, eliminar = boton("Modificar", "chico"), boton("Eliminar", "chico")
            alternar = boton("Desactivar" if s["estado"] == "activa" else "Activar", "chico")
            modificar.clicked.connect(lambda _c, s=s: self.modificar_sena.emit(s))
            eliminar.clicked.connect(lambda _c, s=s: self.eliminar_sena.emit(s))
            alternar.clicked.connect(lambda _c, s=s: self.alternar_sena.emit(s))
            t.setCellWidget(i, 6, _widget_celda(modificar, alternar, eliminar))

    # --- P10 ------------------------------------------------------------
    def _pagina_versiones(self) -> QWidget:
        w, c = self._contenedor()
        c.addWidget(texto("Versiones de modelos", "titulo"))
        c.addWidget(texto("Se guardan la versión activa y la anterior de cada modelo (RF-21)", "secundario"))
        fila = QHBoxLayout()
        self.tarjetas_modelo = {}
        for nombre, titulo in (("mlp", "MLP · señas estáticas"), ("gru", "GRU · señas con movimiento")):
            t = Tarjeta(relleno=20, espacio=8)
            cab = QHBoxLayout()
            lbl = texto(titulo, "subtitulo", ajustar=False)
            cab.addWidget(lbl)
            cab.addStretch()
            insignia = Insignia("activa")
            cab.addWidget(insignia)
            t.capa.addLayout(cab)
            exactitud = texto("", "secundario")
            t.capa.addWidget(exactitud)
            pie = QHBoxLayout()
            anterior = texto("", ajustar=False)
            anterior.setStyleSheet("font-weight: 800;")
            restaurar = boton("Restaurar", "secundario")
            restaurar.clicked.connect(lambda _c, n=nombre: self.restaurar_modelo.emit(n))
            pie.addWidget(anterior)
            pie.addStretch()
            pie.addWidget(restaurar)
            t.capa.addLayout(pie)
            fila.addWidget(t)
            self.tarjetas_modelo[nombre] = (titulo, lbl, insignia, exactitud, anterior, restaurar)
        c.addLayout(fila)
        self.titulo_bitacora = texto("Bitácora", "titulo")
        c.addWidget(self.titulo_bitacora)
        self.tabla_bitacora = _tabla(["Fecha", "Usuario", "Acción"])
        self.tabla_bitacora.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tabla_bitacora.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabla_bitacora.verticalHeader().setDefaultSectionSize(40)
        c.addWidget(self.tabla_bitacora, stretch=1)
        return w

    def poner_versiones(self, versiones: dict, bitacora: list[dict]) -> None:
        for nombre, (titulo, lbl, insignia, exactitud, anterior, restaurar) in self.tarjetas_modelo.items():
            v = versiones.get(nombre, {})
            existe = v.get("existe")
            lbl.setText(f"{titulo} v{v.get('version', 1)}" if existe else titulo)
            insignia.poner("activa" if existe else "Pendiente")
            exactitud.setText(f"Exactitud con personas no vistas: {v['exactitud']:.1%}" if v.get("exactitud") is not None
                              else "Aún no hay modelo entrenado.")
            ant = v.get("anterior")
            anterior.setText(f"Anterior: v{ant} (guardada)" if ant else "Sin versión anterior")
            restaurar.setText(f"Restaurar v{ant}" if ant else "Restaurar")
            restaurar.setEnabled(bool(ant))
        t = self.tabla_bitacora
        t.setRowCount(len(bitacora))
        for i, b in enumerate(bitacora):
            _celda(t, i, 0, b["fecha"])
            item = QTableWidgetItem(b["usuario"])
            item.setForeground(Qt.blue)
            t.setItem(i, 1, item)
            _celda(t, i, 2, b["mensaje"])

    # --- navegación -----------------------------------------------------
    def ir(self, i: int) -> None:
        for j, b in enumerate(self.menu):
            b.setChecked(i == j)
        self.paginas.setCurrentIndex(min(i, 2))

    def permisos(self, rol: str) -> None:
        """El docente solo ve Señas entrenadas, Versiones y Bitácora; el administrador, todo."""
        admin = rol == "administrador"
        self.rol.setText("Administrador" if admin else "Docente")
        self.menu[0].setVisible(admin)
