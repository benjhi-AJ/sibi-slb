"""Modelos de clasificación (RF-03, RF-04): MLP para señas estáticas y GRU para dinámicas.

Ambos reciben landmarks YA normalizados (ver ``landmarks.normalizar``).
Se guardan en formato Keras (``.keras``) junto con un ``.json`` de etiquetas,
como en la tabla ``version_modelo`` (columna ``ruta_keras``).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .landmarks import LARGO_SECUENCIA, N_VALORES, normalizar, normalizar_secuencia

PREFIJO_NADA = "_"  # clases auxiliares (p. ej. «_nada»: mano moviéndose sin hacer una seña dinámica)


def construir_mlp(n_clases: int):
    """MLP: 63 -> 128 -> 64 -> n_clases (softmax)."""
    from tensorflow import keras

    modelo = keras.Sequential([
        keras.layers.Input(shape=(N_VALORES,)),
        keras.layers.Dense(128, activation="relu"),
        keras.layers.Dropout(0.3),
        keras.layers.Dense(64, activation="relu"),
        keras.layers.Dropout(0.3),
        keras.layers.Dense(n_clases, activation="softmax"),
    ], name="mlp_estaticas")
    modelo.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return modelo


def construir_gru(n_clases: int):
    """GRU: secuencia de 30 x 63 -> GRU 64 -> GRU 32 -> n_clases."""
    from tensorflow import keras

    modelo = keras.Sequential([
        keras.layers.Input(shape=(LARGO_SECUENCIA, N_VALORES)),
        keras.layers.GRU(64, return_sequences=True),
        keras.layers.Dropout(0.3),
        keras.layers.GRU(32),
        keras.layers.Dense(32, activation="relu"),
        keras.layers.Dense(n_clases, activation="softmax"),
    ], name="gru_dinamicas")
    modelo.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return modelo


def aumentar(x: np.ndarray, copias: int = 2, ruido: float = 0.01, semilla: int = 0) -> np.ndarray:
    """Aumento simple de datos: ruido gaussiano y escala leve, sobre datos normalizados."""
    rng = np.random.default_rng(semilla)
    extra = []
    for _ in range(copias):
        escala = rng.uniform(0.9, 1.1, size=(len(x),) + (1,) * (x.ndim - 1))
        nuevo = x * escala + rng.normal(0, ruido, size=x.shape)
        nuevo[~np.any(x, axis=-1)] = 0.0  # conservar fotogramas vacíos
        extra.append(nuevo.astype(np.float32))
    return np.concatenate([x, *extra])


class Clasificador:
    """Carga un modelo entrenado y predice la seña con su confianza."""

    def __init__(self, ruta_modelo: Path) -> None:
        import tensorflow as tf
        from tensorflow import keras

        ruta_modelo = Path(ruta_modelo)
        self.modelo = keras.models.load_model(ruta_modelo)
        # En modo «eager» la GRU recorre los 30 pasos en Python (~0,7 s por predicción);
        # compilada como grafo tarda unos milisegundos y se puede usar en vivo a 30 fps.
        self._inferir = tf.function(lambda x: self.modelo(x, training=False), reduce_retracing=True)
        self.etiquetas: list[str] = json.loads(ruta_modelo.with_suffix(".json").read_text(encoding="utf-8"))["etiquetas"]

    def predecir(self, valores_crudos: np.ndarray) -> tuple[str, float]:
        crudos = np.asarray(valores_crudos, np.float32)
        x = (normalizar_secuencia(crudos) if crudos.ndim == 2 else normalizar(crudos))[None, ...]
        prob = self._inferir(x.astype(np.float32)).numpy()[0]
        i = int(np.argmax(prob))
        return self.etiquetas[i], float(prob[i])


def guardar_etiquetas(ruta_modelo: Path, etiquetas: list[str], metricas: dict) -> None:
    datos = {"etiquetas": etiquetas, "metricas": metricas}
    Path(ruta_modelo).with_suffix(".json").write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
