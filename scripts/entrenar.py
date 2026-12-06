"""Entrena el MLP (señas estáticas) o la GRU (señas dinámicas) con los landmarks extraídos.

    python scripts\\entrenar.py --tipo estaticas      # MLP, alfabeto y números
    python scripts\\entrenar.py --tipo dinamicas      # GRU, letras con movimiento

Usa la partición POR PERSONAS de datos/landmarks/particion.json: la exactitud
de prueba se mide con personas que el modelo nunca vio. Compara el resultado
con RNF-02 (85 % estáticas) y RNF-03 (80 % dinámicas).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

import numpy as np  # noqa: E402

from sibi.modelo import clasificadores as cl  # noqa: E402
from sibi.modelo import dataset as ds  # noqa: E402
from sibi.modelo.landmarks import normalizar  # noqa: E402

META = {"estaticas": 0.85, "dinamicas": 0.80}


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


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tipo", choices=["estaticas", "dinamicas"], required=True)
    p.add_argument("--landmarks", type=Path, default=RAIZ_REPO / "datos" / "landmarks")
    p.add_argument("--salida", type=Path, default=RAIZ_REPO / "modelos")
    p.add_argument("--epocas", type=int, default=150)
    p.add_argument("--lote", type=int, default=32)
    a = p.parse_args(argv)

    import tensorflow as tf

    tf.keras.utils.set_random_seed(42)
    part = ds.cargar_particion(a.landmarks)
    xe, ye, etiquetas = ds.cargar_conjunto(a.landmarks, a.tipo, part["entrenamiento"])
    xv, yv, _ = ds.cargar_conjunto(a.landmarks, a.tipo, part["validacion"])
    xp, yp, _ = ds.cargar_conjunto(a.landmarks, a.tipo, part["prueba"])
    print(f"Clases: {len(etiquetas)}  Entrenamiento: {len(xe)}  Validación: {len(xv)}  Prueba: {len(xp)}")
    if len(xe) == 0 or len(xv) == 0:
        print("No hay datos suficientes. Ejecute primero scripts/extraer_landmarks.py")
        return 1

    xe, xv, xp = normalizar(xe), normalizar(xv), normalizar(xp)
    xe_aum = cl.aumentar(xe)
    ye_aum = np.tile(ye, len(xe_aum) // len(xe))
    modelo = cl.construir_mlp(len(etiquetas)) if a.tipo == "estaticas" else cl.construir_gru(len(etiquetas))
    modelo.summary()
    parada = tf.keras.callbacks.EarlyStopping(monitor="val_accuracy", patience=20, restore_best_weights=True)
    modelo.fit(xe_aum, ye_aum, validation_data=(xv, yv), epochs=a.epocas, batch_size=a.lote,
               callbacks=[parada], verbose=2)

    x_eval, y_eval = (xp, yp) if len(xp) else (xv, yv)
    pred = modelo.predict(x_eval, verbose=0).argmax(axis=1)
    exactitud = float(np.mean(pred == y_eval))
    por_clase = metricas_por_clase(y_eval, pred, etiquetas)

    a.salida.mkdir(parents=True, exist_ok=True)
    nombre = "mlp" if a.tipo == "estaticas" else "gru"
    ruta = a.salida / f"{nombre}.keras"
    modelo.save(ruta)
    cl.guardar_etiquetas(ruta, etiquetas, {"exactitud_prueba": exactitud, "por_clase": por_clase,
                                           "personas": part})
    with open(a.salida / f"{nombre}_confusion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["real \\ predicha", *etiquetas])
        for i, e in enumerate(etiquetas):
            w.writerow([e, *[int(np.sum((y_eval == i) & (pred == j))) for j in range(len(etiquetas))]])

    print(f"\n{'Seña':<6}{'Precisión':>10}{'Exhaust.':>10}{'F1':>8}{'n':>6}")
    for f_ in por_clase:
        print(f"{f_['sena']:<6}{f_['precision']:>10.2f}{f_['exhaustividad']:>10.2f}{f_['f1']:>8.2f}{f_['soporte']:>6}")
    meta = META[a.tipo]
    estado = "CUMPLE" if exactitud >= meta else "NO CUMPLE"
    print(f"\nExactitud con personas no vistas: {exactitud:.1%}  (meta {meta:.0%}: {estado})")
    print(f"Modelo guardado en {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
