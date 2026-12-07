"""Gestor de dispositivos: cámaras web USB (RF-01, RF-34).

OpenCV abre la cámara por su índice. En Windows se usa DirectShow, que abre
más rápido que Media Foundation y deja fijar 30 fps. Las cámaras IP o
inalámbricas quedan fuera del alcance (límite del modelo inicial).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass

ANCHO, ALTO, FPS = 1280, 720, 30


@dataclass
class InfoCamara:
    indice: int
    nombre: str


def _backend() -> int:
    import cv2

    return cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY


def _nombres_qt() -> list[str]:
    """Nombres que da Windows a las cámaras (si QtMultimedia está disponible)."""
    try:
        from PyQt5.QtMultimedia import QCameraInfo

        return [c.description() for c in QCameraInfo.availableCameras()]
    except Exception:
        return []


def listar_camaras(maximo: int = 6) -> list[InfoCamara]:
    """Prueba los índices 0..maximo-1 y devuelve las cámaras que responden."""
    import cv2

    nombres = _nombres_qt()
    encontradas = []
    for i in range(maximo):
        cap = cv2.VideoCapture(i, _backend())
        if cap.isOpened():
            ok, _ = cap.read()
            if ok:
                nombre = nombres[i] if i < len(nombres) else f"Cámara {i}"
                encontradas.append(InfoCamara(i, nombre))
        cap.release()
    return encontradas


def abrir_camara(indice: int):
    """Abre la cámara USB elegida a 1280x720 y 30 fps. Devuelve None si falla."""
    import cv2

    cap = cv2.VideoCapture(indice, _backend())
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, ANCHO)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, ALTO)
    cap.set(cv2.CAP_PROP_FPS, FPS)
    return cap
