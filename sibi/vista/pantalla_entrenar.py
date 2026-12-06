"""P04 · Tipo de seña · P05 · Captura de muestras · P06/P07 · Resultado del reentrenamiento."""
from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QVBoxLayout, QWidget

from . import tema
from .componentes import CirculoIcono, Insignia, Tarjeta, boton, texto, vaciar
from .pantalla_inicio import TarjetaOpcion
from .pantalla_traducir import PanelCamara

MUESTRAS_POR_PERSONA = {"estaticas": 40, "dinamicas": 6}
MINIMO_PERSONAS = 5


class TarjetaTipo(TarjetaOpcion):
    """Tarjeta blanca de P04 (Señas estáticas · Señas con movimiento)."""

    def __init__(self, titulo: str, detalle: str, icono: str, fondo_icono: str, color_icono: str, modelo: str) -> None:
        super().__init__(titulo, detalle, icono, tema.BLANCO, tema.TEXTO, fondo_icono, color_icono)
        self.setFixedSize(330, 280)
        self.setStyleSheet(f"#tarjetaOpcion {{ background:{tema.BLANCO}; border-radius: 18px; border: 2px solid {tema.BORDE}; }}"
                           f"#tarjetaOpcion:hover, #tarjetaOpcion:focus {{ border: 3px solid {tema.AZUL_MARINO}; }}")
        for lbl in self.findChildren(QLabel):
            if lbl.text() == titulo:
                lbl.setStyleSheet(f"font-family:{tema.TITULOS}; font-size: 18px; font-weight: 700; color:{tema.AZUL_MARINO};")
            elif lbl.text() == detalle:
                lbl.setStyleSheet(f"font-size: 13px; color:{tema.TEXTO_2};")
        self.layout().insertWidget(self.layout().count() - 1, Insignia(modelo), alignment=Qt.AlignHCenter)


class PantallaTipoSena(QWidget):
    """P04 · Entrenar · Tipo de seña."""

    volver = pyqtSignal()
    elegir = pyqtSignal(str)  # "estaticas" o "dinamicas"
    gestionar = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        volver = boton("Volver", "fantasma", "volver", tema.TEXTO)
        volver.clicked.connect(self.volver.emit)
        arriba = QHBoxLayout()
        arriba.addWidget(volver)
        arriba.addStretch()
        estaticas = TarjetaTipo("SEÑAS ESTÁTICAS", "Letras del alfabeto: A, B, C…", "mano", tema.AZUL_SUAVE,
                                tema.AZUL_MARINO, "Modelo MLP")
        dinamicas = TarjetaTipo("SEÑAS CON MOVIMIENTO", "Palabras: HOLA, GRACIAS…", "capas", tema.NARANJA_SUAVE,
                                tema.NARANJA, "Modelo GRU")
        estaticas.pulsada.connect(lambda: self.elegir.emit("estaticas"))
        dinamicas.pulsada.connect(lambda: self.elegir.emit("dinamicas"))
        fila = QHBoxLayout()
        fila.setSpacing(24)
        fila.addStretch()
        fila.addWidget(estaticas)
        fila.addWidget(dinamicas)
        fila.addStretch()
        gestionar = boton("GESTIONAR SEÑAS ENTRENADAS", "secundario", "lista")
        gestionar.clicked.connect(self.gestionar.emit)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 20, 24, 20)
        capa.addLayout(arriba)
        capa.addStretch(1)
        capa.addWidget(texto("¿Qué tipo de seña quieres entrenar?", "titulo", alinear=Qt.AlignCenter))
        capa.addWidget(texto("Estáticas: letras quietas. Con movimiento: palabras.", "secundario", alinear=Qt.AlignCenter))
        capa.addSpacing(24)
        capa.addLayout(fila)
        capa.addSpacing(20)
        capa.addWidget(gestionar, alignment=Qt.AlignHCenter)
        capa.addStretch(2)


class PantallaCaptura(QWidget):
    """P05 · Entrenar · Captura de muestras."""

    volver = pyqtSignal()
    alternar_camara = pyqtSignal()
    capturar = pyqtSignal(str)  # glosa
    otra_persona = pyqtSignal()
    entrenar = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.tipo = "estaticas"
        volver = boton("Volver", "fantasma", "volver", tema.TEXTO)
        volver.clicked.connect(self.volver.emit)
        arriba = QHBoxLayout()
        arriba.addWidget(volver)
        arriba.addStretch()
        self.camara = PanelCamara("", "ACTIVAR CÁMARA")
        self.camara.boton.clicked.connect(self.alternar_camara.emit)
        self.camara.video.limpiar("Activa la cámara para capturar muestras.")

        d = Tarjeta(espacio=10)
        self.titulo = texto("Nueva seña estática", "subtitulo")
        d.capa.addWidget(self.titulo)
        d.capa.addWidget(texto("PASO 1 · ¿QUÉ SEÑA VAS A ENSEÑAR?", "etiqueta"))
        self.glosa = QLineEdit()
        self.glosa.setPlaceholderText("Ej.: A")
        d.capa.addWidget(texto("Glosa de la seña", "secundario"))
        d.capa.addWidget(self.glosa)
        self.error_glosa = texto("Escribe primero qué seña vas a enseñar.", "error")
        self.error_glosa.hide()
        d.capa.addWidget(self.error_glosa)
        d.capa.addSpacing(6)
        d.capa.addWidget(texto("PASO 2 · CAPTURA LAS MUESTRAS", "etiqueta"))
        self.barra = QProgressBar(textVisible=False)
        self.cuenta = texto("0 / 0", ajustar=False)
        self.cuenta.setStyleSheet("font-weight: 800; font-size: 13px;")
        fila = QHBoxLayout()
        fila.addWidget(self.barra, stretch=1)
        fila.addWidget(self.cuenta)
        d.capa.addLayout(fila)
        self.personas = texto("")
        otra = boton("+ Otra persona", "chico")
        otra.clicked.connect(self.otra_persona.emit)
        fila2 = QHBoxLayout()
        fila2.addWidget(self.personas, stretch=1)
        fila2.addWidget(otra)
        d.capa.addLayout(fila2)
        self.descartes = texto("Las muestras inválidas se descartan solas y no se cuentan.", "terciario")
        d.capa.addWidget(self.descartes)
        self.btn_capturar = boton("CAPTURAR MUESTRA", "acento")
        self.btn_capturar.clicked.connect(self._capturar)
        d.capa.addWidget(self.btn_capturar)
        self.btn_entrenar = boton("ENTRENAR MODELO", "primario")
        self.btn_entrenar.clicked.connect(lambda: self.entrenar.emit(self.glosa_normalizada()))
        d.capa.addWidget(self.btn_entrenar)
        self.progreso = QProgressBar()
        self.progreso.setFormat("Entrenando… %p %")
        self.progreso.setTextVisible(True)
        self.progreso.hide()
        d.capa.addWidget(self.progreso)
        self.nota = texto("", "terciario")
        d.capa.addWidget(self.nota)
        d.capa.addStretch()

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(20)
        cuerpo.addWidget(self.camara, stretch=11)
        cuerpo.addWidget(d, stretch=9)
        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 20, 24, 20)
        capa.setSpacing(16)
        capa.addLayout(arriba)
        capa.addLayout(cuerpo, stretch=1)

    def preparar(self, tipo: str, glosa: str = "") -> None:
        self.tipo = tipo
        mov = tipo == "dinamicas"
        self.titulo.setText("Nueva seña con movimiento" if mov else "Nueva seña estática")
        self.glosa.setPlaceholderText("Ej.: HOLA" if mov else "Ej.: A")
        self.glosa.setText(glosa)
        self.btn_capturar.setText("GRABAR SECUENCIA" if mov else "CAPTURAR MUESTRA")
        self.camara.pie.setText("Las secuencias duran 1 segundo (30 fotogramas)." if mov
                                else "Cada clic toma 10 muestras seguidas: mueve un poco la mano entre clics.")
        self.progreso.hide()

    def glosa_normalizada(self) -> str:
        return self.glosa.text().strip().upper()

    def _capturar(self) -> None:
        g = self.glosa_normalizada()
        self.error_glosa.setVisible(not g)
        if g:
            self.capturar.emit(g)

    def actualizar(self, muestras: int, personas: int, persona_actual: str, descartadas: int, grabando: bool) -> None:
        por_persona = MUESTRAS_POR_PERSONA[self.tipo]
        total = por_persona * MINIMO_PERSONAS
        unidad = "secuencias" if self.tipo == "dinamicas" else "muestras"
        self.barra.setMaximum(total)
        self.barra.setValue(min(muestras, total))
        self.cuenta.setText(f"{muestras} / {total}")
        color = tema.EXITO if personas >= MINIMO_PERSONAS else tema.ERROR
        self.personas.setText(f"<span style='color:{color};font-weight:700'>Personas: {personas} de {MINIMO_PERSONAS}"
                              f"</span> (mínimo 5, ideal 8 a 10) · unas {por_persona} {unidad} por persona · "
                              f"capturando: {persona_actual}")
        self.descartes.setText(f"{descartadas} {unidad} descartadas (sin mano detectada)" if descartadas
                               else "Las muestras inválidas se descartan solas y no se cuentan.")
        listo = muestras >= total and personas >= MINIMO_PERSONAS
        self.btn_entrenar.setEnabled(listo and not grabando)
        self.btn_capturar.setEnabled(not grabando)
        self.nota.setText(f"Se activa al llegar a {total} {unidad} de {MINIMO_PERSONAS} personas distintas.")
        if grabando:
            self.camara.poner_estado(f"● Grabando {unidad[:-1]} {muestras + 1}", tema.ERROR)

    def entrenando(self, porcentaje: int) -> None:
        self.progreso.setVisible(porcentaje >= 0)
        self.progreso.setValue(max(0, porcentaje))
        self.btn_entrenar.setEnabled(porcentaje < 0)
        self.btn_capturar.setEnabled(porcentaje < 0)


class Metrica(QFrame):
    def __init__(self, etiqueta: str, valor: str, detalle: str, bien: bool) -> None:
        super().__init__()
        fondo, color = (tema.EXITO_SUAVE, tema.EXITO) if bien else (tema.ERROR_SUAVE, tema.ERROR)
        self.setObjectName("metrica")
        self.setStyleSheet(f"#metrica {{ background:{fondo}; border-radius: 12px; }} QLabel {{ background: transparent; }}")
        capa = QVBoxLayout(self)
        capa.setContentsMargins(16, 14, 16, 14)
        capa.addWidget(texto(etiqueta, "etiqueta"))
        v = texto(valor, ajustar=False)
        v.setStyleSheet(f"font-family:{tema.TITULOS}; font-size: 30px; font-weight: 700; color:{color};")
        capa.addWidget(v)
        capa.addWidget(texto(detalle, "terciario"))


class PantallaResultado(QWidget):
    """P06 · Resultado (cumple umbrales) · P07 · Resultado (no cumple) · y error técnico."""

    activar = pyqtSignal()
    conservar = pyqtSignal()
    capturar_mas = pyqtSignal()
    descartar = pyqtSignal()
    reintentar = pyqtSignal()
    mas_tarde = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.tarjeta = Tarjeta(relleno=32, espacio=14)
        self.tarjeta.setMaximumWidth(860)
        capa = QVBoxLayout(self)
        capa.addStretch()
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(self.tarjeta, stretch=1)
        fila.addStretch()
        capa.addLayout(fila)
        capa.addStretch()

    def _limpiar(self) -> None:
        vaciar(self.tarjeta.capa)

    def _cabecera(self, icono: str, bien: bool, titulo: str, sub: str) -> None:
        f = QHBoxLayout()
        f.addWidget(CirculoIcono(icono, tema.EXITO_SUAVE if bien else tema.ERROR_SUAVE,
                                 tema.EXITO if bien else tema.ERROR, 48, 24))
        col = QVBoxLayout()
        t = texto(titulo, "subtitulo")
        if not bien:
            t.setStyleSheet(f"color:{tema.ERROR};")
        col.addWidget(t)
        col.addWidget(texto(sub, "terciario"))
        f.addLayout(col, stretch=1)
        self.tarjeta.capa.addLayout(f)

    def _botones(self, *botones) -> None:
        f = QHBoxLayout()
        for b in botones:
            f.addWidget(b)
        self.tarjeta.capa.addLayout(f)

    def mostrar(self, r, glosa: str | None, intento: int, falta: int) -> None:
        """Muestra P06 si ``r.cumple``; si no, P07."""
        self._limpiar()
        modelo = "MLP" if r.tipo == "estaticas" else "GRU"
        sub = f"{modelo} v{r.version} · {r.n_validacion} muestras de personas no vistas" + (f" · seña nueva: {glosa}" if glosa else "")
        caida = r.caida_pp
        if r.cumple:
            self._cabecera("check", True, "Resultado del reentrenamiento", sub)
            fila = QHBoxLayout()
            fila.addWidget(Metrica("EXACTITUD GLOBAL", f"{r.exactitud_global:.1%}", "Umbral mínimo: "
                                   + ("85 %" if r.tipo == "estaticas" else "80 %"), True))
            fila.addWidget(Metrica("CLASES PREVIAS", f"{caida:+.1f} pp" if caida is not None else "—",
                                   "Caída máxima permitida: 3 pp (RNF-12)", True))
            fila.addWidget(Metrica("NUEVA SEÑA", f"{r.exactitud_nueva:.1%}" if r.exactitud_nueva is not None else "—",
                                   f"«{glosa}» supera el mínimo de 85 %" if glosa else "Sin seña nueva", True))
            self.tarjeta.capa.addLayout(fila)
            self.tarjeta.capa.addWidget(texto("✓ Cumple los umbrales: el modelo puede activarse. La versión anterior "
                                              "queda guardada (RF-21).", "exito"))
            activar, conservar = boton("ACTIVAR NUEVO MODELO", "primario"), boton("CONSERVAR VERSIÓN ANTERIOR", "secundario")
            activar.clicked.connect(self.activar.emit)
            conservar.clicked.connect(self.conservar.emit)
            self._botones(activar, conservar)
        else:
            self._cabecera("alerta", False, "El nuevo modelo no cumple los umbrales", sub + f" · intento {intento} de 3")
            fila = QHBoxLayout()
            fila.addWidget(Metrica("NUEVA SEÑA" if glosa else "EXACTITUD GLOBAL",
                                   f"{(r.exactitud_nueva if glosa else r.exactitud_global) or 0:.1%}",
                                   "Mínimo requerido: 85 %", False))
            fila.addWidget(Metrica("CLASES PREVIAS", f"{caida:+.1f} pp" if caida is not None else "—",
                                   "Caída máxima permitida: 3 pp (RNF-12)", caida is None or caida >= -3))
            if r.confunde_con:
                fila.addWidget(Metrica("SE CONFUNDE CON", r.confunde_con, f"en el {r.confusion_pct:.0%} de los casos", False))
            self.tarjeta.capa.addLayout(fila)
            for m in r.motivos:
                self.tarjeta.capa.addWidget(texto("• " + m, "secundario"))
            self.tarjeta.capa.addWidget(texto("✓ No se activó nada: el modelo vigente sigue funcionando y las muestras "
                                              "quedan guardadas.", "info"))
            consejo = f"Qué hacer: captura {falta} muestras más, de preferencia con otra persona"
            if r.confunde_con:
                consejo += f", marcando bien la diferencia con {r.confunde_con}"
            consejo += ". Si tras 3 intentos no se alcanza el umbral, la seña queda «Rechazada» para revisarla con otros docentes."
            self.tarjeta.capa.addWidget(texto(consejo, "secundario"))
            mas, descartar = boton(f"CAPTURAR {falta} MÁS", "acento"), boton("DESCARTAR SEÑA", "peligro")
            mas.clicked.connect(self.capturar_mas.emit)
            descartar.clicked.connect(self.descartar.emit)
            mas.setEnabled(intento < 3)
            self._botones(mas, descartar)

    def mostrar_error(self, error: str, glosa: str, muestras: int) -> None:
        self._limpiar()
        self._cabecera("alerta", False, "El entrenamiento se interrumpió", f"Causa: {error}")
        for linea in ("✓ El modelo vigente no se modificó.",
                      f"✓ Las {muestras} muestras de «{glosa}» siguen guardadas: no hay que capturarlas de nuevo.",
                      "✓ El error quedó anotado en la bitácora."):
            self.tarjeta.capa.addWidget(texto(linea, "secundario"))
        reintentar, despues = boton("REINTENTAR", "primario"), boton("MÁS TARDE", "fantasma")
        reintentar.clicked.connect(self.reintentar.emit)
        despues.clicked.connect(self.mas_tarde.emit)
        self._botones(reintentar, despues)

