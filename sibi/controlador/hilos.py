"""Hilos de trabajo para que la interfaz nunca se congele (RNF-01)."""
from __future__ import annotations

import time

import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QImage

EXT_IMAGEN = (".webp", ".png", ".jpg", ".jpeg")
SEGUNDOS_IMAGEN = 1.2  # tiempo en pantalla de cada seña estática (letra) al deletrear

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
    sena_aceptada = pyqtSignal(str, float, bool)  # seña, confianza, reemplaza la letra anterior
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
                    self.sena_aceptada.emit(aceptada.sena, aceptada.confianza, aceptada.reemplaza)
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
            if seg.ruta_video.lower().endswith(EXT_IMAGEN):  # seña estática: imagen fija
                img = cv2.imdecode(np.fromfile(seg.ruta_video, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    self.fotograma.emit(a_qimage(img))
                    fin = time.monotonic() + SEGUNDOS_IMAGEN
                    while self._activo and time.monotonic() < fin:
                        time.sleep(0.02)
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
