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
    modificar_sena = pyqtSignal(dict)
    eliminar_sena = pyqtSignal(dict)
    alternar_sena = pyqtSignal(dict)
    restaurar_modelo = pyqtSignal(str)
    agregar_video = pyqtSignal()
    ver_video = pyqtSignal(str)
    editar_video = pyqtSignal(str)
    eliminar_video = pyqtSignal(str)

    SECCIONES = [("Entrenadores", "usuarios"), ("Señas entrenadas", "mano"),
                 ("Versiones de modelos", "capas"), ("Bitácora", "historial"), ("Videos de señas", "play")]
    PAGINA_DE_SECCION = [0, 1, 2, 2, 3]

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
        salir = boton("Cerrar sesión", "chico", "salir", tema.TEXTO)
        salir.clicked.connect(self.cerrar_sesion.emit)
        sc.addWidget(self.rol)
        sc.addWidget(salir)
        lc.addWidget(sesion)

        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_entrenadores())
        self.paginas.addWidget(self._pagina_senas())
        self.paginas.addWidget(self._pagina_versiones())
        self.paginas.addWidget(self._pagina_videos())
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
        col.addWidget(texto("Gestión de entrenadores", "titulo"))
        col.addWidget(texto("Docentes acreditados en LSB que pueden entrenar señas", "secundario"))
        cab.addLayout(col, stretch=1)
        nuevo = boton("+ Nuevo entrenador", "primario")
        nuevo.clicked.connect(self.nuevo_entrenador.emit)
        cab.addWidget(nuevo, alignment=Qt.AlignTop)
        c.addLayout(cab)
        self.buscar = QLineEdit(placeholderText="Buscar por nombre o CI…")
        self.buscar.addAction(tema.icono("buscar", tema.TEXTO_3), QLineEdit.LeadingPosition)
        self.buscar.textChanged.connect(lambda _t: self._pintar_entrenadores())
        c.addWidget(self.buscar)
        self.tabla_entrenadores = _tabla(["Nombre", "CI", "Certificación LSB", "Estado", "Acciones"])
        self.tabla_entrenadores.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.tabla_entrenadores.setColumnWidth(4, 230)
        c.addWidget(self.tabla_entrenadores, stretch=1)
        self.vacio_entrenadores = texto("No hay entrenadores que coincidan con la búsqueda.", "secundario")
        c.addWidget(self.vacio_entrenadores)
        c.addWidget(texto("Al crear o editar un entrenador se registran: nombre, CI, correo institucional y certificado "
                          "de LSB (documento adjunto y fecha de vigencia). «Desactivar» no borra al entrenador: solo le "
                          "quita el acceso.", "terciario"))
        return w

    def poner_entrenadores(self, usuarios: list) -> None:
        self._entrenadores = usuarios
        self._pintar_entrenadores()

    def _pintar_entrenadores(self) -> None:
        q = self.buscar.text().strip().lower()
        filas = [u for u in self._entrenadores if not q or q in u.nombres.lower() or q in u.ci.lower()]
        t = self.tabla_entrenadores
        t.setRowCount(len(filas))
        for i, u in enumerate(filas):
            _celda(t, i, 0, u.nombres, True)
            _celda(t, i, 1, u.ci)
            _celda(t, i, 2, u.certificacion)
            t.setCellWidget(i, 3, _widget_celda(Insignia("Activo" if u.activo else "Inactivo")))
            editar = boton("Editar", "chico")
            editar.clicked.connect(lambda _c, id_=u.id: self.editar_entrenador.emit(id_))
            alternar = boton("Desactivar" if u.activo else "Activar", "chico")
            alternar.clicked.connect(lambda _c, id_=u.id: self.alternar_entrenador.emit(id_))
            t.setCellWidget(i, 4, _widget_celda(editar, alternar))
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
                     "Eliminar: además se quita del modelo al reentrenar; sus muestras se archivan 30 días antes de borrarse.",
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

    # --- Videos de señas (Pipeline B, RF-14) ------------------------------
    def _pagina_videos(self) -> QWidget:
        w, c = self._contenedor()
        cab = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(texto("Videos de señas", "titulo"))
        self.resumen_videos = texto("Videos que se muestran al usuario sordo cuando el oyente escribe o habla",
                                    "secundario")
        col.addWidget(self.resumen_videos)
        cab.addLayout(col, stretch=1)
        nuevo = boton("+ Agregar video", "primario")
        nuevo.clicked.connect(self.agregar_video.emit)
        cab.addWidget(nuevo, alignment=Qt.AlignTop)
        c.addLayout(cab)
        self.tabla_videos = _tabla(["Seña", "Sinónimos", "Tipo", "Acciones"])
        self.tabla_videos.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.tabla_videos.setColumnWidth(3, 300)
        c.addWidget(self.tabla_videos, stretch=1)
        for nota in ("Palabras: graba o elige un video por seña. Los sinónimos muestran el mismo video.",
                     "Letras y números: se crean desde el dataset con crear_videos_letras.bat y sirven para "
                     "deletrear las palabras que aún no tienen video."):
            c.addWidget(texto(nota, "terciario"))
        return w

    def poner_videos(self, entradas: list) -> None:
        palabras = [e for e in entradas if not e.es_letra]
        letras = [e for e in entradas if e.es_letra]
        self.resumen_videos.setText(f"{len(palabras)} palabras con video y {len(letras)} letras o números para deletrear")
        t = self.tabla_videos
        t.setRowCount(len(entradas))
        for i, e in enumerate(entradas):
            _celda(t, i, 0, e.glosa, True)
            _celda(t, i, 1, ", ".join(s.lower() for s in e.sinonimos) or "—")
            _celda(t, i, 2, "Letra / número" if e.es_letra else "Palabra")
            ver = boton("Ver", "chico", "play", tema.TEXTO)
            ver.clicked.connect(lambda _c, g=e.glosa: self.ver_video.emit(g))
            botones = [ver]
            if not e.es_letra:
                editar, eliminar = boton("Sinónimos", "chico"), boton("Eliminar", "chico")
                editar.clicked.connect(lambda _c, g=e.glosa: self.editar_video.emit(g))
                eliminar.clicked.connect(lambda _c, g=e.glosa: self.eliminar_video.emit(g))
                botones += [editar, eliminar]
            t.setCellWidget(i, 3, _widget_celda(*botones))

    # --- navegación -----------------------------------------------------
    def ir(self, i: int) -> None:
        for j, b in enumerate(self.menu):
            b.setChecked(i == j)
        self.paginas.setCurrentIndex(self.PAGINA_DE_SECCION[min(i, len(self.PAGINA_DE_SECCION) - 1)])

    def permisos(self, rol: str) -> None:
        """El docente solo ve Señas entrenadas, Versiones y Bitácora; el administrador, todo."""
        admin = rol == "administrador"
        self.rol.setText("Administrador" if admin else "Docente")
        self.menu[0].setVisible(admin)
