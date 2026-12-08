"""Señas con movimiento: normalización con trayectoria, partición por repetición y segmentación."""
import sys
from pathlib import Path

import numpy as np

from sibi.modelo import dataset as ds
from sibi.modelo.landmarks import normalizar, normalizar_secuencia

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import segmentar_dinamicas as sd  # noqa: E402


def _mano(x, y, tam=0.1):
    rng = np.random.default_rng(0)
    p = rng.uniform(0, tam, size=(21, 3)).astype(np.float32)
    p[0] = 0
    p[:, 0] += x
    p[:, 1] += y
    return p.reshape(-1)


def test_normalizar_secuencia_guarda_la_trayectoria():
    quieta = np.stack([_mano(0.5, 0.5) for _ in range(30)])
    movida = np.stack([_mano(0.3 + 0.01 * t, 0.5) for t in range(30)])
    nq, nm = normalizar_secuencia(quieta), normalizar_secuencia(movida)
    # la forma (puntos 1..20) es la misma que con normalizar()
    assert np.allclose(nm.reshape(30, 21, 3)[:, 1:], normalizar(movida).reshape(30, 21, 3)[:, 1:])
    # el punto 0 lleva el recorrido: cero si está quieta, creciente si se mueve
    assert np.allclose(nq.reshape(30, 21, 3)[:, 0], 0)
    x = nm.reshape(30, 21, 3)[:, 0, 0]
    assert x[0] < 0 < x[-1] and np.all(np.diff(x) > 0)


def test_normalizar_secuencia_respeta_fotogramas_sin_mano():
    s = np.stack([_mano(0.5, 0.5) for _ in range(30)])
    s[5] = 0
    n = normalizar_secuencia(s[None])[0]
    assert not np.any(n[5]) and n.shape == (30, 63)


def test_particion_por_sufijo_de_repeticion():
    p = {"entrenamiento": ["P01"], "validacion": [], "prueba": []}
    assert ds.particion_de("V01-ent", p, 3) == "entrenamiento"
    assert ds.particion_de("V01-val", p, 0) == "validacion"
    assert ds.particion_de("V01-pru", p, 0) == "prueba"


def test_repartir_en_bloques():
    for n in range(3, 15):
        r = sd.repartir(n)
        assert len(r) == n and {"entrenamiento", "validacion", "prueba"} <= set(r)
        # bloques contiguos: validación seguida de prueba, sin intercalar
        i = r.index("validacion")
        assert r[i:i + r.count("validacion") + r.count("prueba")] == \
            ["validacion"] * r.count("validacion") + ["prueba"] * r.count("prueba")


def test_detecta_repeticiones_de_un_movimiento_periodico():
    t = np.arange(300)
    # 6 repeticiones de 50 fotogramas: la mano va y vuelve y luego descansa
    x = 0.5 + 0.1 * np.where((t % 50) < 25, np.sin(np.pi * (t % 50) / 25), 0)
    v = np.stack([_mano(xi, 0.5) for xi in x])
    reps = sd.repeticiones(v)
    assert 5 <= len(reps) <= 7
    assert all(ini <= pico <= fin for ini, pico, fin in reps)
