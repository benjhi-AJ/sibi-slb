"""Lógica del Pipeline A en vivo: de landmarks por fotograma a texto (RF-03 a RF-05).

No depende de la cámara ni de TensorFlow, así se puede probar sola: recibe
los landmarks de cada fotograma y uno o dos clasificadores con un método
``predecir(valores) -> (sena, confianza)``.

* Modo "estatico": MLP sobre el fotograma actual.
* Modo "dinamico": GRU sobre los últimos 30 fotogramas.
* Modo "auto": si la muñeca se mueve, GRU; si está quieta, MLP.

Para no escribir letras falsas, una seña se acepta solo cuando la misma
predicción se repite ``estables`` fotogramas seguidos con confianza mayor al
umbral; no se repite la misma letra hasta que la mano desaparece o cambia.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from .landmarks import LARGO_SECUENCIA, N_VALORES

UMBRAL_MOVIMIENTO = 0.02  # desviación de la muñeca (coordenadas 0..1 de la imagen)


@dataclass
class Prediccion:
    sena: str
    confianza: float
    modelo: str  # "MLP" o "GRU"


class Reconocedor:
    def __init__(self, mlp=None, gru=None, umbral: float = 0.8, estables: int = 8, modo: str = "auto") -> None:
        self.mlp, self.gru = mlp, gru
        self.excluir: set[str] = set()  # señas desactivadas: no se reconocen
        self.umbral, self.estables, self.modo = umbral, estables, modo
        self._buffer: deque[np.ndarray] = deque(maxlen=LARGO_SECUENCIA)
        self._candidata: str | None = None
        self._repeticiones = 0
        self._ultima_aceptada: str | None = None

    def reiniciar(self) -> None:
        self._buffer.clear()
        self._candidata, self._repeticiones, self._ultima_aceptada = None, 0, None

    def _en_movimiento(self) -> bool:
        muestras = [f for f in self._buffer if np.any(f)]
        if len(muestras) < LARGO_SECUENCIA // 2:
            return False
        munecas = np.array([f[:2] for f in muestras])
        return float(munecas.std(axis=0).max()) > UMBRAL_MOVIMIENTO

    def procesar(self, valores: np.ndarray | None) -> tuple[Prediccion | None, Prediccion | None]:
        """Recibe los landmarks crudos del fotograma (o None si no hay mano).

        Devuelve (prediccion_actual, sena_aceptada). La primera sirve para
        mostrar en pantalla lo que el modelo ve; la segunda es la que se
        agrega al texto.
        """
        if valores is None:
            self._buffer.append(np.zeros(N_VALORES, np.float32))
            self._candidata, self._repeticiones = None, 0
            if not any(np.any(f) for f in list(self._buffer)[-5:]):
                self._ultima_aceptada = None  # la mano se retiró: se puede repetir letra
            return None, None
        self._buffer.append(np.asarray(valores, np.float32))

        usar_gru = self.gru is not None and (
            self.modo == "dinamico" or (self.modo == "auto" and self._en_movimiento())
        )
        if usar_gru:
            if len(self._buffer) < LARGO_SECUENCIA:
                return None, None
            sena, conf = self.gru.predecir(np.stack(self._buffer))
            actual = Prediccion(sena, conf, "GRU")
        elif self.mlp is not None and self.modo != "dinamico":
            sena, conf = self.mlp.predecir(valores)
            actual = Prediccion(sena, conf, "MLP")
        else:
            return None, None

        if actual.sena in self.excluir or actual.confianza < self.umbral:
            self._candidata, self._repeticiones = None, 0
            return actual, None
        if actual.sena == self._candidata:
            self._repeticiones += 1
        else:
            self._candidata, self._repeticiones = actual.sena, 1
        if self._repeticiones >= self.estables and actual.sena != self._ultima_aceptada:
            self._ultima_aceptada = actual.sena
            if actual.modelo == "GRU":
                self._buffer.clear()  # evita reconocer dos veces el mismo movimiento
            return actual, actual
        return actual, None
