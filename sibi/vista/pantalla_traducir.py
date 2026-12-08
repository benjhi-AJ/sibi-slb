"""P02 · Traducir · De seña a texto o voz   y   P03 · Traducir · De texto o voz a seña."""
from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QStackedWidget, QVBoxLayout, QWidget

from . import tema
from .componentes import Chip, Insignia, Segmentado, Tarjeta, VistaVideo, boton, texto, vaciar


class PanelCamara(QFrame):
    """Panel oscuro con la vista de la cámara, insignia de estado y botón (P02 y P05)."""

    def __init__(self, texto_pie: str, texto_boton: str) -> None:
        super().__init__()
        self.setObjectName("panelCamara")
        self.estado = Insignia("● Cámara apagada", "#374151", tema.BLANCO)
        self.ayuda = texto("Puntos naranjas: puntos de la mano detectados", ajustar=False)
        self.ayuda.setStyleSheet("font-size: 12px; color: #D1D5DB;")
        arriba = QHBoxLayout()
        arriba.addWidget(self.estado)
        arriba.addWidget(self.ayuda)
        arriba.addStretch()
        self.video = VistaVideo("Activa la cámara para empezar a traducir.", tema.FONDO_CAMARA, 12)
        self.contador = texto("", alinear=Qt.AlignCenter, ajustar=False)
        self.contador.setFixedSize(110, 110)
        self.contador.setStyleSheet(f"background:{tema.NARANJA}; color:{tema.TEXTO}; border-radius: 55px; "
                                    f"font-family:{tema.TITULOS}; font-size: 54px; font-weight: 700;")
        self.contador.hide()
        self.pie = texto(texto_pie)
        self.pie.setStyleSheet("font-weight: 700;")
        self.boton = boton(texto_boton, "acento", "camara", tema.TEXTO)
        abajo = QHBoxLayout()
        abajo.addWidget(self.pie, stretch=1)
        abajo.addWidget(self.boton)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(20, 16, 20, 16)
        capa.addLayout(arriba)
        capa.addWidget(self.video, stretch=1)
        capa.addLayout(abajo)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self.contador.setParent(self.video)
        self.contador.move((self.video.width() - 110) // 2, (self.video.height() - 110) // 2)

    def poner_estado(self, texto_estado: str, fondo: str) -> None:
        self.estado.poner(texto_estado, fondo, tema.BLANCO)

    def cuenta(self, n: int) -> None:
        self.contador.setText(str(n))
        self.contador.setVisible(n > 0)
        self.contador.raise_()


class PantallaTraducir(QWidget):
    volver = pyqtSignal()
    cambiar_direccion = pyqtSignal(int)  # 0 seña -> texto, 1 texto -> seña
    alternar_camara = pyqtSignal()
    escuchar_texto = pyqtSignal(str)
    traducir_texto = pyqtSignal(str)
    grabar_voz = pyqtSignal()
    tipo_senas = pyqtSignal(str)  # "estatico", "dinamico" o "auto"
    frase_cambiada = pyqtSignal(str)  # la frase de seña a texto (para la Pantalla 2)

    MODOS = ["estatico", "dinamico", "auto"]

    def __init__(self) -> None:
        super().__init__()
        volver = boton("Volver", "fantasma", "volver", tema.TEXTO)
        volver.clicked.connect(self.volver.emit)
        self.pestanas = Segmentado([("De seña a texto o voz", "mano"), ("De texto o voz a seña", "texto")])
        self.pestanas.cambiado.connect(self._cambiar)
        arriba = QHBoxLayout()
        arriba.addWidget(volver)
        arriba.addSpacing(12)
        arriba.addWidget(self.pestanas)
        arriba.addStretch()
        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_sena())
        self.paginas.addWidget(self._pagina_texto())
        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 20, 24, 20)
        capa.setSpacing(16)
        capa.addLayout(arriba)
        capa.addWidget(self.paginas, stretch=1)

    # --- P02 ------------------------------------------------------------
    def _pagina_sena(self) -> QWidget:
        self.camara = PanelCamara("Ponte frente a la cámara y haz tu seña", "ACTIVAR CÁMARA")
        self.camara.boton.clicked.connect(self.alternar_camara.emit)
        derecha = Tarjeta()
        derecha.capa.addWidget(texto("QUÉ SEÑAS VAS A HACER", "etiqueta"))
        self.selector_tipo = Segmentado([("Estáticas", "mano"), ("Con movimiento", "capas"), ("Ambas", "usuarios")])
        self.selector_tipo.cambiado.connect(lambda i: self.tipo_senas.emit(self.MODOS[i]))
        derecha.capa.addWidget(self.selector_tipo)
        self.ayuda_tipo = texto("", "terciario")
        derecha.capa.addWidget(self.ayuda_tipo)
        derecha.capa.addWidget(texto("TEXTO TRADUCIDO", "etiqueta"))
        caja = QFrame()
        caja.setObjectName("cajaResultado")
        caja.setStyleSheet(f"#cajaResultado {{ background:{tema.AZUL_SUAVE}; border-radius: 14px; }}")
        c = QVBoxLayout(caja)
        c.setContentsMargins(20, 16, 20, 16)
        self.sena_actual = texto("—", "resultado")
        self.sena_actual.setStyleSheet("background: transparent;")
        self.modelo_actual = texto("", ajustar=False)
        self.modelo_actual.setStyleSheet(f"color:{tema.AZUL_MARINO}; font-weight: 700; font-size: 13px; background: transparent;")
        self.confianza = Insignia("Confianza —", tema.EXITO_SUAVE, tema.EXITO)
        fila = QHBoxLayout()
        fila.addWidget(self.modelo_actual)
        fila.addWidget(self.confianza)
        fila.addStretch()
        c.addWidget(self.sena_actual)
        c.addLayout(fila)
        derecha.capa.addWidget(caja)
        derecha.capa.addWidget(texto("Frase hasta ahora", "secundario"))
        self.frase = texto("Activa la cámara para empezar a traducir.")
        self.frase.setStyleSheet("font-size: 20px; font-weight: 700;")
        self.frase.setTextInteractionFlags(Qt.TextSelectableByMouse)
        derecha.capa.addWidget(self.frase)
        derecha.capa.addStretch()
        escuchar = boton("ESCUCHAR", "acento", "altavoz", tema.TEXTO)
        escuchar.clicked.connect(lambda: self.escuchar_texto.emit(self.texto_frase()))
        borrar = boton("Borrar", "fantasma")
        borrar.clicked.connect(self.borrar_frase)
        abajo = QHBoxLayout()
        abajo.addWidget(escuchar, stretch=3)
        abajo.addWidget(borrar, stretch=1)
        derecha.capa.addLayout(abajo)
        pagina = QWidget()
        capa = QHBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(20)
        capa.addWidget(self.camara, stretch=11)
        capa.addWidget(derecha, stretch=8)
        self._palabras: list[str] = []
        return pagina

    # --- P03 ------------------------------------------------------------
    def _pagina_texto(self) -> QWidget:
        izquierda = Tarjeta()
        izquierda.capa.addWidget(texto("ESCRIBE O DICTA TU MENSAJE", "etiqueta"))
        self.entrada = QPlainTextEdit()
        self.entrada.setPlaceholderText("Ej.: Hola profesor, gracias por la ayuda")
        self.entrada.setFixedHeight(120)
        self.entrada.setStyleSheet("font-size: 17px;")
        izquierda.capa.addWidget(self.entrada)
        self.error_texto = texto("Escribe algo o graba tu voz primero.", "error")
        self.error_texto.hide()
        izquierda.capa.addWidget(self.error_texto)
        self.btn_voz = boton("GRABAR VOZ", "secundario", "microfono")
        self.btn_voz.clicked.connect(self.grabar_voz.emit)
        traducir = boton("TRADUCIR A SEÑAS", "primario")
        traducir.clicked.connect(self._traducir)
        fila = QHBoxLayout()
        fila.addWidget(self.btn_voz)
        fila.addWidget(traducir)
        izquierda.capa.addLayout(fila)
        self.vocabulario = texto("", "terciario")
        izquierda.capa.addWidget(self.vocabulario)
        izquierda.capa.addStretch()

        derecha = Tarjeta()
        cab = QHBoxLayout()
        self.palabra = texto("", "subtitulo", ajustar=False)
        self.posicion = Insignia("Sin video", tema.AZUL_SUAVE, tema.AZUL_MARINO)
        cab.addWidget(self.palabra)
        cab.addStretch()
        cab.addWidget(self.posicion)
        derecha.capa.addLayout(cab)
        self.video = VistaVideo("Aquí verás el video de cada seña", tema.AZUL_MARINO, 14)
        derecha.capa.addWidget(self.video, stretch=1)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(8)
        self.chips.addStretch()
        derecha.capa.addLayout(self.chips)
        self.coincidencia = texto("", "terciario")
        derecha.capa.addWidget(self.coincidencia)
        self.aviso_pantalla = texto("", "aviso")
        derecha.capa.addWidget(self.aviso_pantalla)

        pagina = QWidget()
        capa = QHBoxLayout(pagina)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(20)
        capa.addWidget(izquierda, stretch=1)
        capa.addWidget(derecha, stretch=1)
        return pagina

    # --- acciones -------------------------------------------------------
    def _cambiar(self, i: int) -> None:
        self.paginas.setCurrentIndex(i)
        self.cambiar_direccion.emit(i)

    def _traducir(self) -> None:
        t = self.entrada.toPlainText().strip()
        self.error_texto.setVisible(not t)
        if t:
            self.traducir_texto.emit(t)

    # --- métodos para el Controlador ------------------------------------
    def camara_activa(self, activa: bool) -> None:
        self.camara.boton.setText("DETENER CÁMARA" if activa else "ACTIVAR CÁMARA")
        self.camara.poner_estado("● Cámara activa" if activa else "● Cámara apagada", tema.EXITO if activa else "#374151")
        if not activa:
            self.camara.video.limpiar()

    def poner_tipo_senas(self, modo: str) -> None:
        """Marca la opción elegida (sin avisar al controlador) y explica qué se reconoce."""
        self.selector_tipo.elegir(self.MODOS.index(modo) if modo in self.MODOS else 0, emitir=False)
        self.ayuda_tipo.setText({
            "estatico": "Solo el alfabeto y los números con la mano quieta (A, B, C… 1, 2…).",
            "dinamico": "Solo señas con movimiento: J, Z, CH, LL, Ñ, 10 (modelo provisional).",
            "auto": "Las dos: si la mano se mueve usa el modelo de movimiento; puede interrumpir el deletreo.",
        }.get(modo, ""))

    def mostrar_prediccion(self, sena: str, confianza: float, modelo: str) -> None:
        self.sena_actual.setText(sena or "—")
        self.modelo_actual.setText({"MLP": "Estática · MLP", "GRU": "Con movimiento · GRU"}.get(modelo, ""))
        self.confianza.setText(f"Confianza {confianza:.0%}" if sena else "Confianza —")

    def agregar_sena(self, sena: str) -> None:
        self._palabras.append(sena)
        self._pintar_frase()

    def quitar_ultima_sena(self) -> None:
        if self._palabras:
            self._palabras.pop()
            self._pintar_frase()

    def _pintar_frase(self) -> None:
        self.frase.setText("  ".join(self._palabras[-12:]))
        self.frase_cambiada.emit(self.texto_frase())

    def texto_frase(self) -> str:
        return " ".join(self._palabras)

    def borrar_frase(self) -> None:
        self._palabras.clear()
        self._pintar_frase()
        self.mostrar_prediccion("", 0, "")

    def poner_vocabulario(self, palabras: list[str]) -> None:
        muestra = ", ".join(palabras[:8]) + ("…" if len(palabras) > 8 else "")
        self.vocabulario.setText(
            f"Vocabulario actual: {len(palabras)} señas con video ({muestra}). Las palabras que no están se buscan "
            "por significado o se deletrean." if palabras else
            "Aún no hay videos de señas. Copie los videos en datos\\videos_lsb con el nombre de la glosa (HOLA.mp4).")

    def poner_cola(self, glosas: list[str]) -> None:
        vaciar(self.chips)
        self.chips.addStretch()
        for g in glosas[:10]:
            self.chips.insertWidget(self.chips.count() - 1, Chip(g))

    def marcar_reproduccion(self, indice: int, total: int, glosa: str, detalle: str) -> None:
        self.palabra.setText(glosa)
        self.posicion.setText(f"Video {indice + 1} de {total}")
        self.coincidencia.setText(detalle)
        for i in range(self.chips.count() - 1):
            chip = self.chips.itemAt(i).widget()
            chip.estado("hecho" if i < indice else "actual" if i == indice else "pendiente")

    def mostrar_fotograma(self, imagen: QImage) -> None:
        self.video.mostrar(imagen)

    def estado_pantallas(self, hay_segunda: bool) -> None:
        self.aviso_pantalla.setText(
            "Las señas también se muestran a pantalla completa en la Pantalla 2 (usuario sordo)." if hay_segunda else
            "Solo se detectó un monitor: las señas se muestran aquí. Para la pantalla del usuario sordo, conecte el "
            "segundo monitor y elija «Extender» con Windows + P.")
        self.aviso_pantalla.setObjectName("info" if hay_segunda else "aviso")
        self.aviso_pantalla.style().unpolish(self.aviso_pantalla)
        self.aviso_pantalla.style().polish(self.aviso_pantalla)
