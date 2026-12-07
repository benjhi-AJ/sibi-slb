import numpy as np
import pytest

from sibi.modelo.repositorio import Repositorio


@pytest.fixture
def repo(tmp_path):
    return Repositorio(tmp_path / "datos", tmp_path / "modelos")


def test_admin_inicial_y_roles(repo):
    assert repo.autenticar("admin", "admin123", "administrador").rol == "administrador"
    repo.crear_usuario("Ana Choque", "a.choque@inst.edu.bo", "docente", "9234567", ci="9234567")
    assert repo.autenticar("a.choque@inst.edu.bo", "9234567", "docente").nombres == "Ana Choque"
    with pytest.raises(ValueError, match="rol de administrador"):
        repo.autenticar("a.choque@inst.edu.bo", "9234567", "administrador")
    with pytest.raises(ValueError, match="incorrectos"):
        repo.autenticar("admin", "otra", "administrador")


def test_entrenador_desactivado_no_entra(repo):
    u = repo.crear_usuario("Ana", "ana", "docente", "1")
    repo.actualizar_usuario(u.id, activo=False)
    with pytest.raises(ValueError, match="desactivada"):
        repo.autenticar("ana", "1", "docente")


def test_senas_estado_y_archivo(repo):
    carpeta = repo.landmarks / "estaticas" / "A"
    carpeta.mkdir(parents=True)
    np.save(carpeta / "P01.npy", np.ones((4, 63), np.float32))
    np.save(carpeta / "P02.npy", np.ones((3, 63), np.float32))
    [s] = repo.senas()
    assert (s["glosa"], s["muestras"], s["personas"], s["estado"]) == ("A", 7, 2, "activa")
    repo.poner_estado("A", "inactiva", "admin")
    assert repo.inactivas() == {"A"}
    repo.archivar_sena("A", "estaticas", "admin", "prueba")
    assert repo.senas() == [] and not carpeta.exists()
    assert "Eliminó la seña «A»" in repo.bitacora()[0]["mensaje"]


def test_restaurar_version_anterior(repo):
    repo.modelos.mkdir(parents=True)
    for nombre, v in (("mlp", 3), ("mlp_anterior", 2)):
        (repo.modelos / f"{nombre}.keras").write_text(nombre)
        (repo.modelos / f"{nombre}.json").write_text(f'{{"version": {v}}}')
    assert repo.versiones()["mlp"]["version"] == 3 and repo.versiones()["mlp"]["anterior"] == 2
    repo.restaurar_anterior("mlp", "admin")
    assert repo.versiones()["mlp"]["version"] == 2 and repo.versiones()["mlp"]["anterior"] == 3


def test_bloqueo_tras_cinco_intentos_y_reactivar(repo):
    u = repo.crear_usuario("Ana", "ana", "docente", "1")
    for _ in range(4):
        with pytest.raises(ValueError, match="incorrectos"):
            repo.autenticar("ana", "mal", "docente")
    with pytest.raises(ValueError, match="bloqueada"):
        repo.autenticar("ana", "mal", "docente")
    with pytest.raises(ValueError, match="bloqueada"):  # ni con la contraseña correcta
        repo.autenticar("ana", "1", "docente")
    assert repo.bitacora()[0]["accion"] == "bloquear"
    repo.actualizar_usuario(u.id, activo=True)  # reactivar o desbloquear
    assert repo.autenticar("ana", "1", "docente").intentos_fallidos == 0


def test_abrir_repositorio_sin_servidor_usa_archivo(tmp_path):
    from sibi.modelo.repositorio import abrir_repositorio

    repo, aviso = abrir_repositorio("postgresql://nadie:x@127.0.0.1:1/ninguna", tmp_path / "datos", tmp_path / "m")
    assert not repo.en_bd and "sistema.json" in aviso
    assert repo.autenticar("admin", "admin123", "administrador")
