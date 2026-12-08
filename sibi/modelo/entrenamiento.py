"""Reentrenamiento y validación de un modelo candidato (P05 a P07, RNF-02, RNF-03, RNF-12).

El modelo nuevo se guarda como candidato (``mlp_candidato.keras``). Solo se
activa si cumple los umbrales y el docente lo aprueba: así el modelo vigente
nunca se pierde. Al activar, el vigente pasa a ser la versión anterior (RF-21).
"""
from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import clasificadores as cl
from . import dataset as ds
from .landmarks import normalizar, normalizar_secuencia

META_GLOBAL = {"estaticas": 0.85, "dinamicas": 0.80}  # RNF-02, RNF-03
META_NUEVA = 0.85
CAIDA_MAXIMA_PP = 3.0  # RNF-12
NOMBRE = {"estaticas": "mlp", "dinamicas": "gru"}


@dataclass
class Resultado:
    tipo: str
    version: int
    exactitud_global: float
    exactitud_nueva: float | None = None
    previas_nuevo: float | None = None
    previas_anterior: float | None = None
    confunde_con: str | None = None
    confusion_pct: float = 0.0
    n_validacion: int = 0
    motivos: list[str] = field(default_factory=list)
    por_clase: list[dict] = field(default_factory=list)

    @property
    def caida_pp(self) -> float | None:
        if self.previas_nuevo is None or self.previas_anterior is None:
            return None
        return (self.previas_nuevo - self.previas_anterior) * 100

    @property
    def cumple(self) -> bool:
        return not self.motivos


def metricas_por_clase(y: np.ndarray, pred: np.ndarray, etiquetas: list[str]) -> list[dict]:
    filas = []
    for i, e in enumerate(etiquetas):
        vp = int(np.sum((pred == i) & (y == i)))
        fp = int(np.sum((pred == i) & (y != i)))
        fn = int(np.sum((pred != i) & (y == i)))
        p = vp / (vp + fp) if vp + fp else 0.0
        r = vp / (vp + fn) if vp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        filas.append({"sena": e, "precision": p, "exhaustividad": r, "f1": f1, "soporte": int(np.sum(y == i))})
    return filas


def entrenar(tipo: str, landmarks: Path, modelos: Path, nueva_sena: str | None = None,
             excluir: set[str] | None = None, epocas: int = 150, al_avanzar=None) -> Resultado:
    """Entrena un candidato y lo compara con el modelo vigente.

    ``al_avanzar(porcentaje)`` se llama al final de cada época (barra de progreso).
    """
    import tensorflow as tf

    tf.keras.utils.set_random_seed(42)
    partes, etiquetas = ds.cargar_particiones(landmarks, tipo, excluir)
    xe, ye = partes["entrenamiento"]
    xv, yv = partes["validacion"]
    xp, yp = partes["prueba"]
    if len(etiquetas) < 2 or len(xe) == 0 or len(xv) == 0:
        raise ValueError("Faltan datos: se necesitan al menos 2 señas y personas en entrenamiento y validación.")
    norm = normalizar if tipo == "estaticas" else normalizar_secuencia
    xe, xv, xp = norm(xe), norm(xv), norm(xp)
    xa = cl.aumentar(xe)
    ya = np.tile(ye, len(xa) // len(xe))
    modelo = cl.construir_mlp(len(etiquetas)) if tipo == "estaticas" else cl.construir_gru(len(etiquetas))

    class Avance(tf.keras.callbacks.Callback):
        def on_epoch_end(self, epoca, logs=None):
            if al_avanzar:
                al_avanzar(int((epoca + 1) / epocas * 100))

    parada = tf.keras.callbacks.EarlyStopping(monitor="val_accuracy", patience=20, restore_best_weights=True)
    modelo.fit(xa, ya, validation_data=(xv, yv), epochs=epocas, batch_size=32, verbose=0,
               callbacks=[parada, Avance()])

    x_eval, y_eval = (xp, yp) if len(xp) else (xv, yv)
    pred = modelo.predict(x_eval, verbose=0).argmax(axis=1)
    nombre = NOMBRE[tipo]
    anterior = modelos / f"{nombre}.json"
    version = (json.loads(anterior.read_text(encoding="utf-8")).get("version", 1) + 1) if anterior.exists() else 1
    r = Resultado(tipo, version, float(np.mean(pred == y_eval)), n_validacion=len(y_eval),
                  por_clase=metricas_por_clase(y_eval, pred, etiquetas))

    if nueva_sena and nueva_sena in etiquetas:
        i = etiquetas.index(nueva_sena)
        de_nueva = y_eval == i
        if de_nueva.any():
            r.exactitud_nueva = float(np.mean(pred[de_nueva] == i))
            errores = pred[de_nueva][pred[de_nueva] != i]
            if len(errores):
                j = int(np.bincount(errores).argmax())
                r.confunde_con = etiquetas[j]
                r.confusion_pct = float(np.mean(pred[de_nueva] == j))
        previas = ~de_nueva
        if previas.any():
            r.previas_nuevo = float(np.mean(pred[previas] == y_eval[previas]))
            r.previas_anterior = _exactitud_vigente(modelos / f"{nombre}.keras", x_eval[previas],
                                                    [etiquetas[k] for k in y_eval[previas]])

    meta = META_GLOBAL[tipo]
    if r.exactitud_global < meta:
        r.motivos.append(f"Exactitud global {r.exactitud_global:.1%} por debajo de {meta:.0%}")
    if nueva_sena and (r.exactitud_nueva is None or r.exactitud_nueva < META_NUEVA):
        r.motivos.append(f"La nueva seña no llega a {META_NUEVA:.0%}")
    if r.caida_pp is not None and r.caida_pp < -CAIDA_MAXIMA_PP:
        r.motivos.append(f"Las clases previas bajan {abs(r.caida_pp):.1f} pp (máximo {CAIDA_MAXIMA_PP:.0f} pp)")

    modelos.mkdir(parents=True, exist_ok=True)
    candidato = modelos / f"{nombre}_candidato.keras"
    modelo.save(candidato)
    cl.guardar_etiquetas(candidato, etiquetas, {"exactitud_prueba": r.exactitud_global, "por_clase": r.por_clase})
    datos = json.loads(candidato.with_suffix(".json").read_text(encoding="utf-8"))
    datos["version"] = version
    datos["resultado"] = {k: v for k, v in asdict(r).items() if k != "por_clase"}
    candidato.with_suffix(".json").write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    return r


def _exactitud_vigente(ruta: Path, x: np.ndarray, nombres: list[str]) -> float | None:
    """Exactitud del modelo vigente sobre las mismas muestras (para medir la caída)."""
    if not ruta.exists() or not len(x):
        return None
    vigente = cl.Clasificador(ruta)
    prob = vigente.modelo(x, training=False).numpy()
    pred = [vigente.etiquetas[k] for k in prob.argmax(axis=1)]
    return float(np.mean([p == n for p, n in zip(pred, nombres)]))


def activar_candidato(modelos: Path, tipo: str) -> None:
    """El candidato pasa a vigente y el vigente a anterior (RF-21)."""
    nombre = NOMBRE[tipo]
    for ext in (".keras", ".json"):
        vig, ant, cand = (modelos / f"{nombre}{s}{ext}" for s in ("", "_anterior", "_candidato"))
        if vig.exists():
            shutil.move(str(vig), str(ant))
        shutil.move(str(cand), str(vig))


def descartar_candidato(modelos: Path, tipo: str) -> None:
    for ext in (".keras", ".json"):
        (modelos / f"{NOMBRE[tipo]}_candidato{ext}").unlink(missing_ok=True)
