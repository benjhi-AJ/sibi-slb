"""Extracción y normalización de los 21 landmarks de la mano (RF-02).

Usa MediaPipe Hand Landmarker (API "Tasks"). Cada mano produce 21 puntos
(x, y, z), es decir, un vector de 63 valores por fotograma.

Convenciones que deben ser IGUALES en el entrenamiento y en el uso en vivo:

* Los fotogramas se procesan tal como llegan de la cámara o de la foto, sin
  espejarlos. El espejo de la vista previa es solo visual.
* Si MediaPipe dice que la mano es izquierda, se espeja en el eje x para que
  todas las muestras queden como mano derecha (``espejar_izquierda=True``).
* La normalización (``normalizar``) se aplica al entrenar y al predecir, nunca
  al guardar: en disco se guardan los valores crudos de MediaPipe.
"""
from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np

N_PUNTOS = 21
N_VALORES = N_PUNTOS * 3  # 63
LARGO_SECUENCIA = 30  # fotogramas por seña dinámica (GRU)

URL_MODELO = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
RUTA_MODELO_DEFECTO = Path(__file__).resolve().parents[2] / "modelos" / "hand_landmarker.task"


def asegurar_modelo(ruta: Path = RUTA_MODELO_DEFECTO) -> Path:
    """Descarga el modelo de MediaPipe (unos 8 MB) la primera vez.

    Después de la primera descarga el sistema funciona sin internet (RNF-04).
    """
    ruta = Path(ruta)
    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        print(f"Descargando el modelo de MediaPipe en {ruta} ...")
        temporal = ruta.with_suffix(".descarga")
        urllib.request.urlretrieve(URL_MODELO, temporal)
        temporal.replace(ruta)
    return ruta


@dataclass
class ResultadoMano:
    """Landmarks crudos (63 valores) de una mano y su lateralidad."""

    valores: np.ndarray  # forma (63,), float32
    mano: str  # "Right" o "Left" según MediaPipe
    confianza: float


class ExtractorLandmarks:
    """Envuelve MediaPipe Hand Landmarker para fotos y video.

    ``modo="imagen"`` trata cada fotograma por separado (fotos del dataset).
    ``modo="video"`` aprovecha el seguimiento entre fotogramas (cámara en vivo
    y videos), y requiere marcas de tiempo crecientes.
    """

    def __init__(
        self,
        modo: str = "imagen",
        ruta_modelo: Path | None = None,
        confianza_minima: float = 0.5,
        espejar_izquierda: bool = True,
    ) -> None:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        self._modo = modo
        self._espejar_izquierda = espejar_izquierda
        self._ts_ms = 0
        self.ultimos_puntos: np.ndarray | None = None
        modo_mp = vision.RunningMode.VIDEO if modo == "video" else vision.RunningMode.IMAGE
        opciones = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(asegurar_modelo(ruta_modelo or RUTA_MODELO_DEFECTO))),
            running_mode=modo_mp,
            num_hands=1,
            min_hand_detection_confidence=confianza_minima,
            min_hand_presence_confidence=confianza_minima,
            min_tracking_confidence=confianza_minima,
        )
        self._detector = vision.HandLandmarker.create_from_options(opciones)

    def procesar(self, imagen_bgr: np.ndarray, ts_ms: int | None = None) -> ResultadoMano | None:
        """Devuelve los landmarks de la mano más confiable, o None si no hay mano."""
        import cv2

        rgb = cv2.cvtColor(imagen_bgr, cv2.COLOR_BGR2RGB)
        imagen = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        if self._modo == "video":
            # MediaPipe exige marcas de tiempo estrictamente crecientes.
            self._ts_ms = max(self._ts_ms + 1, ts_ms if ts_ms is not None else self._ts_ms + 33)
            resultado = self._detector.detect_for_video(imagen, self._ts_ms)
        else:
            resultado = self._detector.detect(imagen)
        if not resultado.hand_landmarks:
            self.ultimos_puntos = None
            return None
        puntos = resultado.hand_landmarks[0]
        categoria = resultado.handedness[0][0] if resultado.handedness else None
        mano = categoria.category_name if categoria else "Right"
        confianza = float(categoria.score) if categoria else 0.0
        valores = np.array([[p.x, p.y, p.z] for p in puntos], dtype=np.float32)
        self.ultimos_puntos = valores[:, :2].copy()  # sin espejar, para dibujar
        if self._espejar_izquierda and mano == "Left":
            valores[:, 0] = 1.0 - valores[:, 0]
        return ResultadoMano(valores.reshape(-1), mano, confianza)

    def cerrar(self) -> None:
        self._detector.close()

    def __enter__(self) -> "ExtractorLandmarks":
        return self

    def __exit__(self, *_exc) -> None:
        self.cerrar()


def normalizar(valores: np.ndarray) -> np.ndarray:
    """Hace los landmarks independientes de la posición y del tamaño de la mano.

    Resta la muñeca (punto 0) y divide entre la mayor distancia a la muñeca.
    Acepta forma (63,), (N, 63) o (N, T, 63). Los fotogramas vacíos (todo
    ceros, sin mano) se dejan en ceros.
    """
    datos = np.asarray(valores, dtype=np.float32)
    forma = datos.shape
    puntos = datos.reshape(-1, N_PUNTOS, 3)
    vacio = ~np.any(puntos, axis=(1, 2))
    relativo = puntos - puntos[:, :1, :]
    escala = np.linalg.norm(relativo, axis=2).max(axis=1)
    escala[escala < 1e-6] = 1.0
    relativo = relativo / escala[:, None, None]
    relativo[vacio] = 0.0
    return relativo.reshape(forma)


def normalizar_secuencia(valores: np.ndarray) -> np.ndarray:
    """Normalización para la GRU (secuencias de forma (T, 63) o (N, T, 63)).

    ``normalizar`` pone la muñeca en el origen de cada fotograma, así que se
    pierde el recorrido de la mano en el espacio, que es justo lo que distingue
    señas como Z o J. Aquí la forma de la mano se normaliza igual, pero el punto
    0 (la muñeca, que de otro modo siempre vale 0) guarda la posición de la
    muñeca respecto de su posición media en la secuencia, dividida por el tamaño
    medio de la mano. Así el modelo ve la forma y la trayectoria con los mismos
    63 valores por fotograma.
    """
    datos = np.asarray(valores, dtype=np.float32)
    forma = datos.shape
    secs = datos.reshape(-1, forma[-2], N_PUNTOS, 3)
    salida = normalizar(secs.reshape(-1, N_VALORES)).reshape(secs.shape)
    con_mano = np.any(secs, axis=(2, 3))  # (N, T)
    tam = np.linalg.norm(secs - secs[:, :, :1, :], axis=3).max(axis=2)  # (N, T)
    for i in range(len(secs)):
        m = con_mano[i]
        if not m.any():
            continue
        muneca = secs[i, m, 0, :2]
        escala = max(float(tam[i, m].mean()), 1e-6)
        salida[i, m, 0, :2] = (muneca - muneca.mean(axis=0)) / escala
        salida[i, m, 0, 2] = 0.0
    return salida.reshape(forma)


def muestrear_indices(total: int, largo: int = LARGO_SECUENCIA) -> np.ndarray:
    """Índices de ``largo`` fotogramas repartidos de forma uniforme en ``total``."""
    if total <= 0:
        return np.zeros(0, dtype=int)
    return np.linspace(0, total - 1, largo).round().astype(int)
