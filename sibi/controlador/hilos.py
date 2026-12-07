"""Hilos de trabajo para que la interfaz nunca se congele (RNF-01)."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QImage

# Conexiones entre los 21 puntos, para dibujar la mano en la vista previa
CONEXIONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
              (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


def a_qimage(bgr: np.ndarray) -> QImage:
    import cv2

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    alto, ancho, _ = rgb.shape
    return QImage(rgb.data, ancho, alto, 3 * ancho, QImage.Format_RGB888).copy()


class HiloCamara(QThread):
    """Pipeline A: cámara USB -> MediaPipe -> MLP/GRU -> texto."""

    fotograma = pyqtSignal(QImage)
    prediccion = pyqtSignal(str, float, str)  # seña, confianza, modelo ("" si no hay)
    sena_aceptada = pyqtSignal(str, float)
    landmarks = pyqtSignal(object)  # valores crudos (63,) o None, para la captura de muestras
    desconectada = pyqtSignal(str)

    FALLOS_PERMITIDOS = 15  # ~0,5 s sin imagen = cámara desconectada (RF-34)

    def __init__(self, indice: int, reconocedor=None) -> None:
        super().__init__()
        self.indice = indice
        self.reconocedor = reconocedor  # None durante la captura de muestras
        self._activo = True

    def detener(self) -> None:
        self._activo = False
        self.wait(2000)

    def run(self) -> None:
        import cv2

        from sibi.modelo.camara import abrir_camara
        from sibi.modelo.landmarks import ExtractorLandmarks

        cap = abrir_camara(self.indice)
        if cap is None:
            self.desconectada.emit(f"No se pudo abrir la cámara {self.indice}.")
            return
        fallos = 0
        inicio = time.monotonic()
        with ExtractorLandmarks("video") as extractor:
            while self._activo:
                ok, frame = cap.read()
                if not ok:
                    fallos += 1
                    if fallos >= self.FALLOS_PERMITIDOS:
                        self.desconectada.emit("La cámara se desconectó. Elija otra cámara.")
                        break
                    time.sleep(0.03)
                    continue
                fallos = 0
                ts = int((time.monotonic() - inicio) * 1000)
                # Se procesa el fotograma SIN espejar (igual que las fotos del dataset)
                r = extractor.procesar(frame, ts)
                valores = r.valores if r else None
                self.landmarks.emit(valores)
                actual = aceptada = None
                if self.reconocedor is not None:
                    actual, aceptada = self.reconocedor.procesar(valores)
                vista = cv2.flip(frame, 1)  # espejo solo para que el usuario se vea natural
                if r is not None:
                    self._dibujar_mano(vista, frame, extractor)
                self.fotograma.emit(a_qimage(vista))
                if self.reconocedor is not None:
                    self.prediccion.emit(actual.sena if actual else "", actual.confianza if actual else 0.0,
                                         actual.modelo if actual else "")
                if aceptada:
                    self.sena_aceptada.emit(aceptada.sena, aceptada.confianza)
        cap.release()

    @staticmethod
    def _dibujar_mano(vista, frame, extractor) -> None:
        import cv2

        puntos = getattr(extractor, "ultimos_puntos", None)
        if puntos is None:
            return
        alto, ancho = vista.shape[:2]
        pix = [(int((1 - x) * ancho), int(y * alto)) for x, y in puntos]  # espejado como la vista
        for a, b in CONEXIONES:
            cv2.line(vista, pix[a], pix[b], (0, 200, 255), 2)
        for p in pix:
            cv2.circle(vista, p, 4, (255, 255, 255), -1)


class HiloReproductor(QThread):
    """Reproduce en orden los videos de una frase (RF-11, RF-12).

    Emite los fotogramas; el Controlador decide en qué ventana se muestran,
    así, si cambia el monitor a mitad de la frase, sigue sin perder la posición.
    """

    fotograma = pyqtSignal(QImage)
    segmento = pyqtSignal(int)  # índice del video que empieza
    terminado = pyqtSignal()

    SEGUNDOS_IMAGEN = 1.2  # tiempo que se muestra cada letra estática

    def __init__(self, segmentos) -> None:
        super().__init__()
        self.segmentos = segmentos
        self._activo = True

    def detener(self) -> None:
        self._activo = False
        self.wait(2000)

    def run(self) -> None:
        import cv2

        for i, seg in enumerate(self.segmentos):
            if not self._activo:
                break
            self.segmento.emit(i)
            if Path(seg.ruta_video).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                self._mostrar_imagen(seg.ruta_video)
                continue
            cap = cv2.VideoCapture(seg.ruta_video)
            pausa = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 30)
            while self._activo:
                t0 = time.monotonic()
                ok, frame = cap.read()
                if not ok:
                    break
                self.fotograma.emit(a_qimage(frame))
                time.sleep(max(0.0, pausa - (time.monotonic() - t0)))
            cap.release()
        self.terminado.emit()


    def _mostrar_imagen(self, ruta: str) -> None:
        """Letra estática: muestra la imagen SEGUNDOS_IMAGEN (se reenvía por si cambia el monitor)."""
        import cv2

        img = cv2.imdecode(np.fromfile(ruta, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return
        qimg = a_qimage(img)
        fin = time.monotonic() + self.SEGUNDOS_IMAGEN
        while self._activo and time.monotonic() < fin:
            self.fotograma.emit(qimg)
            time.sleep(0.1)


class HiloGrabacion(QThread):
    """Graba un video corto de una seña con la cámara USB (Administración → Videos de señas).

    Muestra la vista previa en espejo, cuenta 3-2-1 y graba ``segundos`` SIN
    espejar (el usuario sordo ve la seña tal como la hace la persona).
    """

    fotograma = pyqtSignal(QImage)
    cuenta = pyqtSignal(int)  # 3, 2, 1 y 0 = grabando
    progreso = pyqtSignal(float)  # 0 a 1 mientras graba
    listo = pyqtSignal(str)  # ruta del video grabado
    error = pyqtSignal(str)

    def __init__(self, indice: int) -> None:
        super().__init__()
        self.indice = indice
        self._activo = True
        self._pedido: float | None = None

    def grabar(self, segundos: float) -> None:
        self._pedido = float(segundos)

    def detener(self) -> None:
        self._activo = False
        self.wait(3000)

    def run(self) -> None:
        import cv2

        from sibi.modelo.camara import abrir_camara

        cap = abrir_camara(self.indice)
        if cap is None:
            self.error.emit(f"No se pudo abrir la cámara {self.indice}. Revise «Cámara y pantallas».")
            return
        cuadros: list | None = None  # fotogramas de la grabación en curso (640 px de ancho)
        inicio_grab = fin = cuenta_hasta = 0.0
        ultimo_numero = None
        while self._activo:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.03)
                continue
            ahora = time.monotonic()
            if self._pedido is not None and cuadros is None and not cuenta_hasta:
                cuenta_hasta = ahora + 3
            if cuenta_hasta and cuadros is None:
                numero = int(np.ceil(cuenta_hasta - ahora))
                if numero > 0:
                    if numero != ultimo_numero:
                        self.cuenta.emit(numero)
                        ultimo_numero = numero
                else:
                    cuadros, inicio_grab, fin = [], ahora, ahora + self._pedido
                    self.cuenta.emit(0)
            if cuadros is not None:
                alto, ancho = frame.shape[:2]
                f = 640 / ancho if ancho > 640 else 1.0
                cuadros.append(cv2.resize(frame, (int(ancho * f), int(alto * f))) if f != 1.0 else frame.copy())
                self.progreso.emit(min(1.0, (ahora - inicio_grab) / self._pedido))
                if ahora >= fin:
                    self._guardar(cuadros, ahora - inicio_grab)
                    cuadros, cuenta_hasta, ultimo_numero, self._pedido = None, 0.0, None, None
            vista = cv2.flip(frame, 1)
            if cuadros is not None:
                cv2.circle(vista, (30, 30), 12, (40, 40, 230), -1)  # punto rojo: grabando
            self.fotograma.emit(a_qimage(vista))
            time.sleep(max(0.0, 1 / 30 - (time.monotonic() - ahora)))
        cap.release()

    def _guardar(self, cuadros: list, duracion: float) -> None:
        """Escribe el video con los fps reales de la cámara, para que no se vea acelerado."""
        import cv2

        from sibi.modelo.videoteca import ruta_temporal_ascii

        if not cuadros:
            self.error.emit("No se recibió imagen de la cámara durante la grabación.")
            return
        ruta = ruta_temporal_ascii(".mp4")
        fps = max(5.0, min(60.0, len(cuadros) / max(duracion, 0.1)))
        alto, ancho = cuadros[0].shape[:2]
        escritor = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), fps, (ancho, alto))
        for c in cuadros:
            escritor.write(c)
        escritor.release()
        self.listo.emit(str(ruta))


class HiloTarea(QThread):
    """Ejecuta una función lenta (traducir, escuchar) fuera de la interfaz."""

    listo = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, funcion, *args) -> None:
        super().__init__()
        self.funcion, self.args = funcion, args

    def run(self) -> None:
        try:
            self.listo.emit(self.funcion(*self.args))
        except Exception as e:
            self.error.emit(str(e))
