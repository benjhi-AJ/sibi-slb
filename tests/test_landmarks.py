import numpy as np

from sibi.modelo.landmarks import muestrear_indices, normalizar


def mano(desplazamiento=0.0, escala=1.0, semilla=0):
    rng = np.random.default_rng(semilla)
    puntos = rng.uniform(0.3, 0.6, size=(21, 3)).astype(np.float32)
    return (puntos * escala + desplazamiento).reshape(-1)


def test_normalizar_no_depende_de_posicion_ni_tamano():
    base = normalizar(mano())
    np.testing.assert_allclose(base, normalizar(mano(desplazamiento=0.2)), atol=1e-5)
    np.testing.assert_allclose(base, normalizar(mano(escala=2.0)), atol=1e-5)


def test_normalizar_muneca_en_origen_y_escala_unitaria():
    n = normalizar(mano()).reshape(21, 3)
    np.testing.assert_allclose(n[0], 0.0, atol=1e-7)
    assert abs(np.linalg.norm(n, axis=1).max() - 1.0) < 1e-5


def test_normalizar_secuencia_conserva_fotogramas_vacios():
    seq = np.stack([mano(), np.zeros(63, np.float32), mano(semilla=1)])[None]
    n = normalizar(seq)
    assert n.shape == (1, 3, 63)
    assert not np.any(n[0, 1])


def test_muestrear_indices():
    idx = muestrear_indices(90, 30)
    assert len(idx) == 30 and idx[0] == 0 and idx[-1] == 89
    assert len(muestrear_indices(10, 30)) == 30  # videos cortos repiten fotogramas
