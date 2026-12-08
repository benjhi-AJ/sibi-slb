"""Controlador: une la Vista con el Modelo (patrón MVC).

* Navegación entre las pantallas P01 a P10 y los accesos (V01, V02).
* Pipeline A (P02): cámara USB -> MediaPipe -> MLP/GRU -> texto y voz.
* Pipeline B (P03): texto o voz -> videos LSB en la ventana principal y en la
  pantalla del usuario sordo (monitor 2), con cambio en caliente si el monitor
  se conecta o desconecta (RF-30 a RF-33, RNF-18).
* Entrenar (P04 a P07): captura de muestras, reentrenamiento y aprobación.
* Administración (P08 a P10): entrenadores, señas, versiones y bitácora.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from sibi.config import RAIZ_REPO, Configuracion
from sibi.controlador.hilos import HiloCamara, HiloReproductor, HiloTarea
from sibi.modelo import bd, camara, entrenamiento
from sibi.modelo.landmarks import LARGO_SECUENCIA, N_VALORES
from sibi.modelo.reconocedor import Reconocedor
from sibi.modelo.repositorio import Repositorio
from sibi.modelo.traductor_texto import TraductorTexto
from sibi.modelo.voz import Sintetizador, escuchar
from sibi.vista import tema
from sibi.vista.dialogos import (
    DialogoAcceso, DialogoCamaraPantallas, DialogoConfirmar, DialogoEliminarSena, DialogoEntrenador,
    DialogoContrasena, DialogoModificarSena,
)
from sibi.vista.pantalla_entrenar import MINIMO_PERSONAS, MUESTRAS_POR_PERSONA
from sibi.vista.pantallas import GestorPantallas
from sibi.vista.ventana_interpretacion import VentanaInterpretacion
from sibi.vista.ventana_principal import VentanaPrincipal

MUESTRAS_POR_CLIC = 10  # señas estáticas: cada clic toma 10 fotogramas con mano


class _Avance(QObject):
    """Lleva el porcentaje de entrenamiento del hilo de trabajo a la interfaz."""

    porcentaje = pyqtSignal(int)


def _cargar_clasificador(ruta: Path):
    if not ruta.exists():
        return None
    from sibi.modelo.clasificadores import Clasificador

    return Clasificador(ruta)


class Controlador:
    def __init__(self, config: Configuracion | None = None, repo: Repositorio | None = None) -> None:
        self.config = config or Configuracion.cargar()
        self.repo = repo or Repositorio(dsn=self.config.bd_dsn)
        self.landmarks = self.repo.landmarks
        self.modelos = self.repo.modelos
        self.vista = VentanaPrincipal()
        self.interpretacion = VentanaInterpretacion()
        self.pantallas = GestorPantallas(self.config.pantalla_interpretacion)
        self.voz = Sintetizador()
        self.usuario = None
        self.hilo_camara: HiloCamara | None = None
        self.reproductor: HiloReproductor | None = None
        self._segmentos: list = []
        self._tareas: list[HiloTarea] = []
        self._captura = {"tipo": "estaticas", "glosa": "", "persona": "", "descartadas": 0, "recoger": None}
        self._intentos: dict[str, int] = {}
        self._cuenta = QTimer(interval=1000, timeout=self._paso_cuenta)
        self._cuenta_n = 0

        modo = self.config.modo_senas if self.config.modo_senas in ("estatico", "dinamico", "auto") else "estatico"
        self.reconocedor = Reconocedor(umbral=self.config.umbral_confianza, estables=self.config.fotogramas_estables,
                                       modo=modo)
        self.vista.traducir.poner_tipo_senas(modo)
        self.recargar_modelos()
        self.traductor = TraductorTexto(Path(self.config.carpeta_videos), self.config.bd_dsn)
        self._conectar()

    # ================================================================ arranque
    def _conectar(self) -> None:
        v = self.vista
        v.abrir_config.connect(self.abrir_config)
        v.pedir_admin.connect(lambda: self.entrar_admin(0))
        v.cerrar_sesion.connect(self.cerrar_sesion)
        v.inicio.ir_traducir.connect(lambda: self.ir("traducir"))
        v.inicio.ir_entrenar.connect(self.entrar_entrenar)
        t = v.traducir
        t.volver.connect(lambda: self.ir("inicio"))
        t.cambiar_direccion.connect(lambda _i: self.detener_camara())
        t.alternar_camara.connect(lambda: self.alternar_camara(self.reconocedor))
        t.tipo_senas.connect(self.cambiar_tipo_senas)
        t.frase_cambiada.connect(self.interpretacion.poner_frase)
        t.escuchar_texto.connect(lambda txt: self.voz.decir(txt or "Primero haz una seña"))
        t.traducir_texto.connect(self.traducir)
        t.grabar_voz.connect(self.grabar_voz)
        e = v.entrenar
        e.volver.connect(lambda: self.ir("inicio"))
        e.elegir.connect(self.preparar_captura)
        e.gestionar.connect(lambda: self.entrar_admin(1))
        c = v.captura
        c.volver.connect(lambda: self.ir("entrenar"))
        c.alternar_camara.connect(lambda: self.alternar_camara(None))
        c.capturar.connect(self.capturar)
        c.otra_persona.connect(self.otra_persona)
        c.entrenar.connect(self.entrenar)
        c.glosa.textChanged.connect(lambda _t: self._actualizar_captura())
        r = v.resultado
        r.activar.connect(self.activar_modelo)
        r.conservar.connect(self.conservar_modelo)
        r.capturar_mas.connect(lambda: self.preparar_captura(self._captura["tipo"], self._captura["glosa"]))
        r.descartar.connect(self.descartar_sena)
        r.reintentar.connect(lambda: self.entrenar(self._captura["glosa"]))
        r.mas_tarde.connect(lambda: self.ir("entrenar"))
        a = v.admin
        a.inicio.connect(lambda: self.ir("inicio"))
        a.cerrar_sesion.connect(self.cerrar_sesion)
        a.nuevo_entrenador.connect(lambda: self.editar_entrenador(None))
        a.editar_entrenador.connect(self.editar_entrenador)
        a.alternar_entrenador.connect(self.alternar_entrenador)
        a.cambiar_contrasena.connect(self.cambiar_mi_contrasena)
        a.restablecer_contrasena.connect(self.restablecer_contrasena)
        a.alternar_sena.connect(self.alternar_sena)
        a.eliminar_sena.connect(self.eliminar_sena)
        a.modificar_sena.connect(self.modificar_sena)
        a.restaurar_modelo.connect(self.restaurar_modelo)
        self.pantallas.cambio.connect(lambda _p: self.actualizar_pantallas())

    def mostrar(self) -> None:
        self.vista.show()
        self.vista.traducir.poner_vocabulario(self.traductor.vocabulario())
        self.actualizar_pantallas()
        if self.reconocedor.mlp is None and self.reconocedor.gru is None:
            self.vista.mensaje("Aún no hay modelos entrenados: ejecute scripts\\entrenar.py o entrene desde «Entrenar».")
        elif self.repo.dsn and not self.repo.en_linea:
            self.vista.mensaje("Sin conexión a la base de datos: se trabaja con la copia local y los cambios se "
                               "guardarán en PostgreSQL cuando vuelva la conexión.")
            print(f"Aviso: base de datos no disponible ({self.repo.aviso_bd}).")

    def recargar_modelos(self) -> None:
        self.reconocedor.mlp = _cargar_clasificador(self.modelos / "mlp.keras")
        self.reconocedor.gru = _cargar_clasificador(self.modelos / "gru.keras")
        self.reconocedor.excluir = self.repo.inactivas()
        self.reconocedor.reiniciar()

    # ================================================================ navegación
    def ir(self, nombre: str) -> None:
        if nombre not in ("traducir", "captura"):
            self.detener_camara()
        if nombre != "traducir" and self.reproductor is not None:
            self.reproductor.detener()
        self.vista.ir(nombre)

    def _iniciar_sesion(self, rol: str) -> bool:
        if self.usuario is not None and (rol == "docente" or self.usuario.rol == "administrador"):
            return True
        d = DialogoAcceso(rol, lambda u, c: self.repo.autenticar(u, c, rol), self.vista)
        if d.exec_():
            self.usuario = d.usuario
            self.vista.sesion(self.usuario)
            self.repo.registrar(self.usuario.usuario, "Inició sesión")
            if self.repo.contrasena_inicial(self.usuario.id):
                self.vista.mensaje("Aún usas la contraseña inicial. Cámbiala en Administración → «Cambiar mi contraseña».")
            return True
        return False

    def entrar_entrenar(self) -> None:
        if self._iniciar_sesion("docente"):
            self.ir("entrenar")

    def entrar_admin(self, seccion: int) -> None:
        if not self._iniciar_sesion("administrador" if seccion == 0 else "docente"):
            return
        a = self.vista.admin
        a.permisos(self.usuario.rol)
        if self.usuario.rol != "administrador" and seccion == 0:
            seccion = 1
        self.refrescar_admin()
        a.ir(seccion)
        self.ir("admin")

    def cerrar_sesion(self) -> None:
        self.usuario = None
        self.vista.sesion(None)
        self.ir("inicio")
        self.vista.mensaje("Sesión cerrada.")

    # ================================================================ cámara
    def alternar_camara(self, reconocedor) -> None:
        if self.hilo_camara is not None:
            self.detener_camara()
        else:
            self.iniciar_camara(reconocedor)

    def _panel_camara(self):
        return self.vista.captura.camara if self.vista.actual == "captura" else self.vista.traducir.camara

    def iniciar_camara(self, reconocedor) -> None:
        if reconocedor is not None:
            reconocedor.reiniciar()
        h = HiloCamara(self.config.camara_indice, reconocedor)
        panel = self._panel_camara()
        h.fotograma.connect(panel.video.mostrar)
        h.prediccion.connect(self.vista.traducir.mostrar_prediccion)
        h.sena_aceptada.connect(self._sena_reconocida)
        h.landmarks.connect(self._recoger_muestra)
        h.desconectada.connect(self._camara_perdida)
        if reconocedor is not None:  # De seña a texto: también en la Pantalla 2 (usuario sordo)
            p2 = self.interpretacion
            if self.reproductor is not None:
                self.reproductor.detener()
            p2.empezar_sena_a_texto(self.vista.traducir.texto_frase())
            h.fotograma.connect(p2.poner_camara)
            h.prediccion.connect(p2.poner_reconocimiento)
            h.landmarks.connect(lambda valores: p2.mano_presente() if valores is not None else None)
            self._sena_a_texto_p2 = True
        self.hilo_camara = h
        h.start()
        self.vista.traducir.camara_activa(True)
        panel.boton.setText("DETENER CÁMARA")
        panel.poner_estado("● Cámara activa", tema.EXITO)

    def detener_camara(self) -> None:
        if self.hilo_camara is not None:
            self.hilo_camara.detener()
            self.hilo_camara = None
        if getattr(self, "_sena_a_texto_p2", False):
            self._sena_a_texto_p2 = False
            self.interpretacion.terminar_sena_a_texto()
        self._cuenta.stop()
        self._captura["recoger"] = None
        for panel in (self.vista.traducir.camara, self.vista.captura.camara):
            panel.boton.setText("ACTIVAR CÁMARA")
            panel.poner_estado("● Cámara apagada", "#374151")
            panel.cuenta(0)
            panel.video.limpiar()
        self._actualizar_captura()

    def _camara_perdida(self, mensaje: str) -> None:
        self.hilo_camara = None
        self.detener_camara()
        self.vista.mensaje(mensaje)
        self.abrir_config()

    # ================================================================ Pipeline A (P02)
    def cambiar_tipo_senas(self, modo: str) -> None:
        """Estáticas (solo MLP), Con movimiento (solo GRU) o Ambas; se recuerda en config.json."""
        falta = (modo != "estatico" and self.reconocedor.gru is None) or (modo != "dinamico" and self.reconocedor.mlp is None)
        self.reconocedor.modo = modo
        self.reconocedor.reiniciar()
        self.vista.traducir.poner_tipo_senas(modo)
        self.vista.traducir.mostrar_prediccion("", 0, "")
        self.config.modo_senas = modo
        self.config.guardar()
        if falta:
            self.vista.mensaje("Falta el modelo entrenado para ese tipo de señas: entrénelo desde «Entrenar».")

    def _sena_reconocida(self, sena: str, confianza: float, reemplaza: bool = False) -> None:
        if reemplaza:  # la letra anterior era el inicio de esta seña con movimiento (L → LL)
            self.vista.traducir.quitar_ultima_sena()
        self.vista.traducir.agregar_sena(sena)
        self._historial("A", "landmarks", sena, confianza, 0)

    # ================================================================ Pipeline B (P03)
    def traducir(self, texto: str) -> None:
        inicio = time.monotonic()

        def listo(segmentos):
            ms = int((time.monotonic() - inicio) * 1000)
            if not segmentos:
                self.vista.mensaje(f"No hay videos de señas para «{texto}».")
                return
            glosas = " ".join(s.glosa for s in segmentos)
            self._historial("B", texto, glosas, segmentos[0].similitud, ms, segmentos[0].id_sena)
            self.reproducir(segmentos)

        self._en_segundo_plano(self.traductor.traducir, listo, texto)

    def reproducir(self, segmentos) -> None:
        if self.reproductor is not None:
            self.reproductor.detener()
        self._segmentos = segmentos
        glosas = [s.glosa for s in segmentos]
        self.vista.traducir.poner_cola(glosas)
        self.interpretacion.poner_cola(glosas)
        r = HiloReproductor(segmentos)
        r.fotograma.connect(self._fotograma_sena)
        r.segmento.connect(self._segmento)
        r.terminado.connect(self.interpretacion.terminar)
        self.reproductor = r
        r.start()

    def _fotograma_sena(self, imagen) -> None:
        # La posición del video la lleva el reproductor: si el monitor 2 aparece o
        # desaparece a mitad de la frase, se sigue mostrando sin perderla.
        self.vista.traducir.mostrar_fotograma(imagen)
        if self.interpretacion.isVisible():
            self.interpretacion.mostrar_fotograma(imagen)

    def _segmento(self, i: int) -> None:
        s = self._segmentos[i]
        if s.similitud is None:
            detalle = f"«{s.glosa}»: sin seña para la palabra, se deletrea con el alfabeto manual"
        elif s.similitud >= 0.999:
            detalle = f"«{s.glosa}»: coincidencia exacta en el vocabulario"
        else:
            detalle = f"seña más cercana: {s.glosa} · similitud {s.similitud:.2f} (Sentence-BERT)"
        self.vista.traducir.marcar_reproduccion(i, len(self._segmentos), s.glosa, detalle)
        self.interpretacion.marcar(i, len(self._segmentos), s.glosa)

    def grabar_voz(self) -> None:
        b = self.vista.traducir.btn_voz
        b.setText("ESCUCHANDO…")
        b.setEnabled(False)

        def listo(texto: str):
            b.setText("GRABAR VOZ")
            b.setEnabled(True)
            if texto:
                self.vista.traducir.entrada.setPlainText(texto)
                self.traducir(texto)
            else:
                self.vista.mensaje("No se entendió. Intente de nuevo.")

        def error(e: str):
            b.setText("GRABAR VOZ")
            b.setEnabled(True)
            self.vista.mensaje(f"No se pudo usar el micrófono: {e}")

        self._en_segundo_plano(escuchar, listo, error=error)

    # ================================================================ cámara y pantallas
    def actualizar_pantallas(self) -> None:
        pantalla = self.pantallas.pantalla_interpretacion()
        if pantalla is not None and self.config.senas_en_pantalla2:
            self.interpretacion.mostrar_en(pantalla)
        else:
            self.interpretacion.hide()
        self.vista.traducir.estado_pantallas(self.interpretacion.isVisible())

    def abrir_config(self) -> None:
        d = DialogoCamaraPantallas(self.vista)

        def buscar():
            d.poner_camaras(camara.listar_camaras(), self.config.camara_indice)

        def detectar():
            d.poner_pantallas(self.pantallas.pantallas(), self.pantallas.pantalla_interpretacion(),
                              self.config.senas_en_pantalla2)

        d.buscar_camaras.connect(buscar)
        d.detectar_pantallas.connect(detectar)
        buscar()
        detectar()
        if d.exec_():
            elegida = d.camara_elegida()
            if elegida is not None:
                self.config.camara_indice = elegida
            self.config.senas_en_pantalla2 = d.mostrar_en_p2()
            segunda = self.pantallas.pantalla_interpretacion()
            self.config.pantalla_interpretacion = segunda.name() if segunda else self.config.pantalla_interpretacion
            self.config.guardar()
            self.actualizar_pantallas()
            self.vista.mensaje("Guardado. Las señas se verán en la Pantalla 2." if self.interpretacion.isVisible()
                               else "Guardado. Las señas se verán en la ventana principal.")

    # ================================================================ Entrenar (P05)
    def _carpeta_captura(self) -> Path:
        c = self._captura
        return self.landmarks / c["tipo"] / c["glosa"]

    def preparar_captura(self, tipo: str, glosa: str = "") -> None:
        self._captura.update({"tipo": tipo, "glosa": glosa, "persona": "", "descartadas": 0, "recoger": None})
        self.vista.captura.preparar(tipo, glosa)
        self.ir("captura")
        self._actualizar_captura()

    def _conteo(self) -> tuple[int, int]:
        carpeta = self._carpeta_captura()
        if not self._captura["glosa"] or not carpeta.exists():
            return 0, 0
        tam = [len(np.load(f, mmap_mode="r")) for f in carpeta.glob("*.npy")]
        return sum(tam), sum(t > 0 for t in tam)

    def _actualizar_captura(self) -> None:
        c = self._captura
        c["glosa"] = self.vista.captura.glosa_normalizada()
        muestras, personas = self._conteo()
        if not c["persona"]:
            c["persona"] = self._siguiente_persona()
        self.vista.captura.actualizar(muestras, personas, c["persona"], c["descartadas"], c["recoger"] is not None)

    def _siguiente_persona(self) -> str:
        carpeta = self._carpeta_captura()
        usados = [int(f.stem[1:]) for f in carpeta.glob("C*.npy") if f.stem[1:].isdigit()] if carpeta.exists() else []
        return f"C{max(usados + [0]) + 1:02d}"

    def otra_persona(self) -> None:
        self._captura["persona"] = ""
        self._actualizar_captura()
        self.vista.mensaje(f"Ahora captura con la persona {self._captura['persona']}.")

    def capturar(self, glosa: str) -> None:
        if self.hilo_camara is None:
            self.iniciar_camara(None)
        c = self._captura
        c["glosa"] = glosa
        if c["tipo"] == "estaticas":
            c["recoger"] = {"muestras": [], "objetivo": MUESTRAS_POR_CLIC, "vistos": 0}
            self._actualizar_captura()
        else:
            self._cuenta_n = 3
            self.vista.captura.camara.cuenta(3)
            self._cuenta.start()

    def _paso_cuenta(self) -> None:
        self._cuenta_n -= 1
        self.vista.captura.camara.cuenta(self._cuenta_n)
        if self._cuenta_n <= 0:
            self._cuenta.stop()
            self._captura["recoger"] = {"muestras": [], "objetivo": LARGO_SECUENCIA, "vistos": 0}
            self._actualizar_captura()

    def _recoger_muestra(self, valores) -> None:
        r = self._captura["recoger"]
        if r is None:
            return
        r["vistos"] += 1
        if self._captura["tipo"] == "estaticas":
            if valores is not None:
                r["muestras"].append(valores)
            elif r["vistos"] % 10 == 0:
                self._captura["descartadas"] += 1
            if len(r["muestras"]) >= r["objetivo"] or r["vistos"] >= 90:  # ~3 s como máximo
                self._guardar_muestras(np.stack(r["muestras"]) if r["muestras"] else None)
        else:
            r["muestras"].append(valores if valores is not None else np.zeros(N_VALORES, np.float32))
            if len(r["muestras"]) >= LARGO_SECUENCIA:
                seq = np.stack(r["muestras"])
                con_mano = int(np.any(seq, axis=1).sum())
                self._guardar_muestras(seq[None] if con_mano >= LARGO_SECUENCIA // 2 else None)

    def _guardar_muestras(self, nuevas) -> None:
        c = self._captura
        c["recoger"] = None
        if nuevas is None or not len(nuevas):
            c["descartadas"] += 1
            self.vista.mensaje("No se detectó bien la mano: la muestra se descartó.")
        else:
            carpeta = self._carpeta_captura()
            carpeta.mkdir(parents=True, exist_ok=True)
            archivo = carpeta / f"{c['persona']}.npy"
            previas = np.load(archivo) if archivo.exists() else None
            datos = np.concatenate([previas, nuevas]) if previas is not None and len(previas) else nuevas
            np.save(archivo, datos.astype(np.float32))
            inicio = len(previas) if previas is not None else 0
            self.repo.registrar_muestras([{
                "origen": "app", "usuario": self.usuario.usuario if self.usuario else "",
                "tipo": c["tipo"], "glosa": c["glosa"], "participante": c["persona"],
                "ruta_npy": archivo.relative_to(self.landmarks).as_posix(),
                "fila_inicio": inicio, "fila_fin": len(datos)}])
            meta = MUESTRAS_POR_PERSONA[c["tipo"]]
            if len(datos) >= meta:
                self.vista.mensaje(f"La persona {c['persona']} ya tiene {len(datos)}: pulse «+ Otra persona».")
        self.vista.captura.camara.poner_estado("● Cámara activa", tema.EXITO)
        self._actualizar_captura()

    # ================================================================ reentrenamiento (P06, P07)
    def entrenar(self, glosa: str) -> None:
        c = self._captura
        c["glosa"] = glosa
        self.detener_camara()
        avance = _Avance()
        avance.porcentaje.connect(self.vista.captura.entrenando)
        self.vista.captura.entrenando(0)
        self._intentos[glosa] = self._intentos.get(glosa, 0) + 1
        usuario = self.usuario.usuario if self.usuario else "?"
        self.repo.registrar(usuario, f"Inició el entrenamiento con «{glosa}» (intento {self._intentos[glosa]})")

        def listo(r):
            self.vista.captura.entrenando(-1)
            self._resultado = r
            if not r.cumple and self._intentos[glosa] >= 3:
                self.repo.poner_estado(glosa, "rechazada", usuario, "no alcanzó los umbrales en 3 intentos")
            muestras, _ = self._conteo()
            falta = MUESTRAS_POR_PERSONA[c["tipo"]] if c["tipo"] == "dinamicas" else MUESTRAS_POR_CLIC
            self.vista.resultado.mostrar(r, glosa, self._intentos[glosa], falta)
            self.ir("resultado")

        def error(e: str):
            self.vista.captura.entrenando(-1)
            self.repo.registrar(usuario, f"Error técnico al entrenar «{glosa}»: {e}; modelo vigente sin cambios")
            self.vista.resultado.mostrar_error(e, glosa, self._conteo()[0])
            self.ir("resultado")

        self._en_segundo_plano(entrenamiento.entrenar, listo, c["tipo"], self.landmarks, self.modelos, glosa,
                               self.repo.inactivas(), 150, avance.porcentaje.emit, error=error)
        self._avance = avance

    def activar_modelo(self) -> None:
        tipo = self._captura["tipo"]
        entrenamiento.activar_candidato(self.modelos, tipo)
        nombre = entrenamiento.NOMBRE[tipo].upper()
        usuario = self.usuario.usuario if self.usuario else "?"
        self.repo.registrar_version(entrenamiento.NOMBRE[tipo], usuario)
        self.repo.registrar(usuario,
                            f"Activó el modelo {nombre} v{self._resultado.version} (nueva seña {self._captura['glosa']})")
        self.recargar_modelos()
        self.vista.mensaje(f"Modelo {nombre} v{self._resultado.version} activado. La versión anterior quedó guardada.")
        self.ir("entrenar")

    def conservar_modelo(self) -> None:
        entrenamiento.descartar_candidato(self.modelos, self._captura["tipo"])
        self.repo.registrar(self.usuario.usuario if self.usuario else "?", "Conservó la versión anterior del modelo")
        self.vista.mensaje("Se conservó la versión anterior del modelo.")
        self.ir("entrenar")

    def descartar_sena(self) -> None:
        c = self._captura
        entrenamiento.descartar_candidato(self.modelos, c["tipo"])
        self.repo.archivar_sena(c["glosa"], c["tipo"], self.usuario.usuario if self.usuario else "?",
                                "descartada tras no cumplir los umbrales")
        self.vista.mensaje(f"La seña «{c['glosa']}» se descartó; sus muestras quedaron en datos\\archivo.")
        self.ir("entrenar")

    # ================================================================ Administración (P08 a P10)
    def refrescar_admin(self) -> None:
        if self.repo.pendientes:  # reintenta guardar en la base lo que quedó pendiente
            if self.repo.sincronizar():
                self.vista.mensaje("Se guardaron en la base de datos los cambios pendientes.")
        a = self.vista.admin
        a.poner_entrenadores(self.repo.usuarios())  # entrenadores y administradores
        a.poner_senas(self.repo.senas())
        a.poner_versiones(self.repo.versiones(), self.repo.bitacora())

    def _es_ultimo_admin(self, u) -> bool:
        """True si «u» es el único administrador activo (no se le puede quitar el rol ni desactivar)."""
        activos = [x for x in self.repo.usuarios() if x.rol == "administrador" and x.activo]
        return u.rol == "administrador" and u.activo and len(activos) <= 1

    def _es_yo(self, u) -> bool:
        return self.usuario is not None and u.id == self.usuario.id

    def editar_entrenador(self, id_: int | None) -> None:
        actual = next((u for u in self.repo.usuarios() if u.id == id_), None)
        bloqueado = actual is not None and (self._es_yo(actual) or self._es_ultimo_admin(actual))
        d = DialogoEntrenador(self.vista, actual.__dict__ if actual else None, rol_bloqueado=bloqueado)
        if not d.exec_():
            return
        datos = d.datos()
        rol = datos.pop("rol")
        nombre_rol = "administrador" if rol == "administrador" else "entrenador"
        try:
            if actual:
                if not bloqueado:
                    datos["rol"] = rol
                self.repo.actualizar_usuario(id_, **datos)
                cambio = f" (ahora {nombre_rol})" if not bloqueado and rol != actual.rol else ""
                self.repo.registrar(self.usuario.usuario, f"Editó al usuario {datos['nombres']}{cambio}")
            else:
                usuario = datos["correo"] or datos["ci"]
                self.repo.crear_usuario(datos.pop("nombres"), usuario, rol, contrasena=datos["ci"], **datos)
                self.repo.registrar(self.usuario.usuario, f"Registró al {nombre_rol} {usuario}")
                self.vista.mensaje(f"{nombre_rol.capitalize()} creado. Usuario: {usuario} · contraseña inicial: su CI.")
        except ValueError as e:
            self.vista.mensaje(str(e))
        self.refrescar_admin()

    def cambiar_mi_contrasena(self) -> None:
        if self.usuario is None:
            return
        d = DialogoContrasena(self.vista, lambda c: self.repo.contrasena_correcta(self.usuario.id, c))
        if not d.exec_():
            return
        self.repo.cambiar_contrasena(self.usuario.id, d.contrasena())
        self.usuario = next(u for u in self.repo.usuarios() if u.id == self.usuario.id)
        self.repo.registrar(self.usuario.usuario, "Cambió su contraseña")
        self.vista.mensaje("Contraseña actualizada.")

    def restablecer_contrasena(self, id_: int) -> None:
        u = next(u for u in self.repo.usuarios() if u.id == id_)
        if self._es_yo(u):
            return self.cambiar_mi_contrasena()
        d = DialogoContrasena(self.vista, para=u.nombres)
        if not d.exec_():
            return
        self.repo.cambiar_contrasena(id_, d.contrasena())
        self.repo.registrar(self.usuario.usuario, f"Restableció la contraseña de {u.nombres}")
        self.vista.mensaje(f"Se restableció la contraseña de {u.nombres}.")

    def alternar_entrenador(self, id_: int) -> None:
        u = next(u for u in self.repo.usuarios() if u.id == id_)
        if u.activo and self._es_yo(u):
            self.vista.mensaje("No puedes desactivar tu propia cuenta.")
            return
        if self._es_ultimo_admin(u):
            self.vista.mensaje("Es el único administrador activo: crea o activa otro administrador antes de desactivarlo.")
            return
        if u.activo:
            d = DialogoConfirmar(f"¿Desactivar a {u.nombres}?",
                                 "No se borra del sistema. Ya no podrá entrenar señas hasta que lo reactives.",
                                 "Desactivar", self.vista)
            if not d.exec_():
                return
        self.repo.actualizar_usuario(id_, activo=not u.activo)
        self.repo.registrar(self.usuario.usuario, f"{'Desactivó' if u.activo else 'Reactivó'} a {u.nombres}")
        self.vista.mensaje(f"{u.nombres} fue {'desactivado' if u.activo else 'reactivado'}.")
        self.refrescar_admin()

    def alternar_sena(self, s: dict) -> None:
        nuevo = "inactiva" if s["estado"] == "activa" else "activa"
        self.repo.poner_estado(s["glosa"], nuevo, self.usuario.usuario)
        self.reconocedor.excluir = self.repo.inactivas()
        self.vista.mensaje(f"«{s['glosa']}» ahora está {nuevo}.")
        self.refrescar_admin()

    def eliminar_sena(self, s: dict) -> None:
        d = DialogoEliminarSena(s["glosa"], s["tipo"], s["muestras"], self.vista)
        if d.exec_():
            carpeta = "estaticas" if s["tipo"] == "Estática" else "dinamicas"
            self.repo.archivar_sena(s["glosa"], carpeta, self.usuario.usuario, d.motivo.text().strip())
            self.reconocedor.excluir = self.repo.inactivas()
            self.vista.mensaje(f"«{s['glosa']}» se eliminó. Reentrene el modelo para quitar su clase.")
            self.refrescar_admin()

    def modificar_sena(self, s: dict) -> None:
        d = DialogoModificarSena(s["glosa"], s["muestras"], s["version"], self.vista)
        if not d.exec_():
            return
        carpeta = "estaticas" if s["tipo"] == "Estática" else "dinamicas"
        if d.opcion == d.CORREGIR:
            nueva = d.glosa.text().strip().upper()
            if nueva and nueva != s["glosa"]:
                try:
                    self.repo.renombrar_sena(s["glosa"], nueva, carpeta, self.usuario.usuario)
                except ValueError as e:
                    self.vista.mensaje(str(e))
            self.refrescar_admin()
        else:
            self.repo.archivar_sena(s["glosa"], carpeta, self.usuario.usuario, "la seña cambió de forma")
            self.repo.poner_estado(s["glosa"], "en_revision", self.usuario.usuario)
            self.repo.subir_version(s["glosa"])
            self.preparar_captura(carpeta, s["glosa"])

    def restaurar_modelo(self, nombre: str) -> None:
        self.repo.restaurar_anterior(nombre, self.usuario.usuario)
        self.recargar_modelos()
        self.vista.mensaje(f"Se restauró la versión anterior del modelo {nombre.upper()}.")
        self.refrescar_admin()

    # ================================================================ utilidades
    def _en_segundo_plano(self, funcion, al_terminar, *args, error=None) -> None:
        t = HiloTarea(funcion, *args)
        t.listo.connect(al_terminar)
        t.error.connect(error or (lambda e: self.vista.mensaje(f"Error: {e}")))
        t.finished.connect(lambda: self._tareas.remove(t) if t in self._tareas else None)
        self._tareas.append(t)
        t.start()

    def _historial(self, direccion, entrada, salida, confianza, ms, id_sena=None) -> None:
        if not self.traductor.dsn:
            return
        try:
            with bd.conectar(self.traductor.dsn) as con:
                bd.registrar_traduccion(con, direccion, entrada, salida, confianza, ms, id_sena)
        except Exception:
            pass  # el historial no debe interrumpir la traducción

    def cerrar(self) -> None:
        self.detener_camara()
        if self.reproductor is not None:
            self.reproductor.detener()
        for t in list(self._tareas):
            t.wait(3000)
        self.interpretacion.close()


__all__ = ["Controlador", "RAIZ_REPO", "MINIMO_PERSONAS"]
