import json

import numpy as np
import pytest

tf = pytest.importorskip("tensorflow")

from sibi.modelo import entrenamiento as en  # noqa: E402


def _mano(rng, centro):
    return (centro + rng.normal(0, 0.01, 63)).astype(np.float32)


def test_entrena_valida_y_activa(tmp_path):
    rng = np.random.default_rng(0)
    landmarks, modelos = tmp_path / "landmarks", tmp_path / "modelos"
    centros = {s: rng.uniform(0.2, 0.8, 63) for s in ("A", "B", "C")}
    for sena, centro in centros.items():
        (landmarks / "estaticas" / sena).mkdir(parents=True)
        for p in range(1, 6):  # 5 personas capturadas desde la app: C01..C05
            np.save(landmarks / "estaticas" / sena / f"C{p:02d}.npy", np.stack([_mano(rng, centro) for _ in range(20)]))
    r = en.entrenar("estaticas", landmarks, modelos, nueva_sena="C", epocas=40)
    assert r.exactitud_global > 0.9 and r.exactitud_nueva > 0.9 and r.cumple, r.motivos
    assert (modelos / "mlp_candidato.keras").exists()
    en.activar_candidato(modelos, "estaticas")
    assert json.loads((modelos / "mlp.json").read_text())["version"] == 1
    assert not (modelos / "mlp_candidato.keras").exists()
