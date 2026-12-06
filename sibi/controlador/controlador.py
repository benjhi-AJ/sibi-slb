"""Controlador: une la Vista con el Modelo (patrón MVC).

* Pipeline A (LSB -> texto y voz) en ``HiloCamara``.
* Pipeline B (texto o voz -> LSB) en ``HiloTarea`` + ``HiloReproductor``.
* Decide en qué ventana se ven las señas: pantalla 2 si existe, si no la
  ventana principal; y cambia en caliente si el monitor se conecta o
  desconecta (RF-33, RNF-18).
"""
from __future__ import annotations

import time
from pathlib import Path

from sibi.config import Configuracion
from sibi.controlador.hilos import HiloCamara, HiloReproductor, HiloTarea
from sibi.modelo import bd, camara
from sibi.modelo.reconocedor import Reconocedor
from sibi.modelo.traductor_texto import TraductorTexto
from sibi.modelo.voz import Sintetizador, escuchar
from sibi.vista.pantallas import GestorPantallas
from sibi.vista.ventana_interpretacion import VentanaInterpretacion
from sibi.vista.ventana_principal import VentanaPrincipal


def _cargar_clasificador(ruta: str):
    if not Path(ruta).exists():
        return None
    from sibi.modelo.clasificadores import Clasificador

    return Clasificador(Path(ruta))


class Controlador:
    def __init__(self, config: Configuracion | None = None) -> None:
        self.config = config or Configuracion.cargar()
        self.vista = VentanaPrincipal()
        self.interpretacion = VentanaInterpretacion()
        self.pantallas = GestorPantallas(self.config.pantalla_interpretacion)
        self.voz = Sintetizador()
        self.hilo_camara: HiloCamara | None = None
        self.reproductor: HiloReproductor | None = None
        self._tareas: list[HiloTarea] = []

        mlp = _cargar_clasificador(self.config.modelo_mlp)
        gru = _cargar_clasificador(self.config.modelo_gru)
        self.reconocedor = Reconocedor(mlp, gru, self.config.umbral_confianza, self.config.fotogramas_estables)
        if mlp is None and gru is None:
            self.vista.mensaje("Aún no hay modelos entrenados en modelos/. Ejecute scripts/entrenar.py.")
        self.traductor = TraductorTexto(Path(self.config.carpeta_videos), self.config.bd_dsn)

        v = self.vista
        v.pedir_camaras.connect(self.buscar_camaras)
        v.elegir_camara.connect(self.cambiar_camara)
        v.iniciar_camara.connect(self.iniciar_camara)
        v.detener_camara.connect(self.detener_camara)
        v.cambiar_modo.connect(self._cambiar_modo)
        v.leer_texto.connect(self.voz.decir)
        v.traducir_texto.connect(self.traducir)
        v.usar_microfono.connect(self.escuchar)
        self.pantallas.cambio.connect(self.actualizar_pantallas)

    def mostrar(self) -> None:
        self.vista.show()
        self.buscar_camaras()
        self.actualizar_pantallas(self.pantallas.pantalla_interpretacion())

    # --- dispositivos (CU-F) ----------------------------------------
    def buscar_camaras(self) -> None:
        camaras = camara.listar_camaras()
        self.vista.poner_camaras(camaras, self.config.camara_indice)
        if camaras and self.config.camara_indice not in [c.indice for c in camaras]:
            self.cambiar_camara(camaras[0].indice)

    def cambiar_camara(self, indice: int) -> None:
        if indice is None or indice < 0:
            return
        self.config.camara_indice = indice
        self.config.guardar()
        if self.hilo_camara is not None:
            self.detener_camara()
            self.iniciar_camara()

    def actualizar_pantallas(self, pantalla) -> None:
        if pantalla is not None:
            self.interpretacion.mostrar_en(pantalla)
            self.vista.estado_pantallas(True, pantalla.name())
        else:
            self.interpretacion.hide()
            self.vista.estado_pantallas(False)

    def _panel_destino(self):
        if self.interpretacion.isVisible():
            return self.interpretacion.panel
        return self.vista.panel_senas

    # --- Pipeline A -------------------------------------------------
    def iniciar_camara(self) -> None:
        if self.hilo_camara is not None:
            return
        self.reconocedor.reiniciar()
        h = HiloCamara(self.config.camara_indice, self.reconocedor)
        h.fotograma.connect(self.vista.mostrar_camara)
        h.prediccion.connect(self.vista.mostrar_prediccion)
        h.sena_aceptada.connect(self._sena_reconocida)
        h.desconectada.connect(self._camara_perdida)
        self.hilo_camara = h
        h.start()

    def detener_camara(self) -> None:
        if self.hilo_camara is not None:
            self.hilo_camara.detener()
            self.hilo_camara = None
        self.vista.camara_detenida()

    def _camara_perdida(self, mensaje: str) -> None:
        self.hilo_camara = None
        self.vista.camara_detenida(mensaje)
        self.vista.mensaje(mensaje)
        self.buscar_camaras()

    def _cambiar_modo(self, modo: str) -> None:
        self.reconocedor.modo = modo
        self.reconocedor.reiniciar()

    def _sena_reconocida(self, sena: str, confianza: float) -> None:
        self.vista.agregar_texto(sena)
        self._historial("A", "landmarks", sena, confianza, 0)

    # --- Pipeline B -------------------------------------------------
    def traducir(self, texto: str) -> None:
        inicio = time.monotonic()

        def listo(segmentos):
            ms = int((time.monotonic() - inicio) * 1000)
            if not segmentos:
                self.vista.mensaje(f"No hay señas para «{texto}».")
                return
            glosas = " ".join(s.glosa for s in segmentos)
            self.vista.mensaje(f"{glosas}  ({ms} ms)")
            self._historial("B", texto, glosas, segmentos[0].similitud, ms, segmentos[0].id_sena)
            self.reproducir(segmentos)

        self._en_segundo_plano(self.traductor.traducir, listo, texto)

    def reproducir(self, segmentos) -> None:
        if self.reproductor is not None:
            self.reproductor.detener()
        r = HiloReproductor(segmentos)
        r.fotograma.connect(lambda img: self._panel_destino().mostrar_fotograma(img))
        r.glosa.connect(lambda g: self._panel_destino().mostrar_glosa(g))
        self.reproductor = r
        r.start()

    def escuchar(self) -> None:
        self.vista.mensaje("Escuchando...")

        def listo(texto: str):
            if texto:
                self.vista.entrada.setText(texto)
                self.traducir(texto)
            else:
                self.vista.mensaje("No se entendió. Intente de nuevo.")

        self._en_segundo_plano(escuchar, listo)

    # --- utilidades -------------------------------------------------
    def _en_segundo_plano(self, funcion, al_terminar, *args) -> None:
        t = HiloTarea(funcion, *args)
        t.listo.connect(al_terminar)
        t.error.connect(lambda e: self.vista.mensaje(f"Error: {e}"))
        t.finished.connect(lambda: self._tareas.remove(t))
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
        self.interpretacion.close()
