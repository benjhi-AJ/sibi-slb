"""Pruebas de RepositorioBD contra un PostgreSQL real.

Se ejecutan solo si existe la variable SIBI_BD_PRUEBA con una base vacía que se
puede borrar (las tablas se recrean en cada prueba), por ejemplo::

    set SIBI_BD_PRUEBA=postgresql://postgres:postgres@localhost:5432/sibi_prueba
"""
import os

import numpy as np
import pytest

DSN = os.environ.get("SIBI_BD_PRUEBA")
pytestmark = pytest.mark.skipif(not DSN or DSN.rstrip("/").endswith("/sibi_lsb"),
                                reason="sin SIBI_BD_PRUEBA (nunca la base sibi_lsb: las pruebas la borran)")


@pytest.fixture
def repo(tmp_path):
    from sibi.modelo import bd
    from sibi.modelo.repositorio import RepositorioBD

    with bd.conectar(DSN) as con:
        con.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    bd.crear_esquema(DSN)
    return RepositorioBD(DSN, tmp_path / "datos", tmp_path / "modelos")


def test_usuarios_en_postgresql(repo):
    from sibi.modelo import bd

    admin = repo.autenticar("admin", "admin123", "administrador")
    assert admin.rol == "administrador" and admin.hash.startswith("$2b$")
    u = repo.crear_usuario("Ana Choque", "a.choque@inst.edu.bo", "docente", "9234567", ci="9234567",
                           correo="a.choque@inst.edu.bo", vence="2027-03")
    assert repo.autenticar("A.CHOQUE@inst.edu.bo", "9234567", "docente").nombres == "Ana Choque"
    with pytest.raises(ValueError, match="administrador"):
        repo.autenticar("a.choque@inst.edu.bo", "9234567", "administrador")
    with pytest.raises(ValueError, match="Ya existe"):
        repo.crear_usuario("Otra", "a.choque@inst.edu.bo", "docente", "1")
    repo.actualizar_usuario(u.id, nombres="Ana María Choque", vence="2028-01", activo=False)
    [d] = repo.usuarios("docente")
    assert (d.nombres, d.vence, d.ci, d.activo) == ("Ana María Choque", "2028-01", "9234567", False)
    with pytest.raises(ValueError, match="desactivada"):
        repo.autenticar("a.choque@inst.edu.bo", "9234567", "docente")
    with pytest.raises(ValueError, match="mes válido"):
        repo.actualizar_usuario(u.id, vence="2028-13")
    with bd.conectar(DSN) as con:
        assert con.execute("SELECT count(*) FROM usuario").fetchone()[0] == 2


def test_bloqueo_en_postgresql(repo):
    from sibi.modelo import bd

    u = repo.crear_usuario("Ana", "ana", "docente", "1")
    for _ in range(4):
        with pytest.raises(ValueError, match="incorrectos"):
            repo.autenticar("ana", "mal", "docente")
    with pytest.raises(ValueError, match="bloqueada"):
        repo.autenticar("ana", "mal", "docente")
    with bd.conectar(DSN) as con:
        assert con.execute("SELECT bloqueado_hasta > now() FROM usuario WHERE usuario = 'ana'").fetchone()[0]
    with pytest.raises(ValueError, match="bloqueada"):
        repo.autenticar("ana", "1", "docente")
    repo.actualizar_usuario(u.id, activo=True)
    assert repo.autenticar("ana", "1", "docente")
    assert repo.bitacora()[0]["accion"] == "bloquear"


def test_senas_y_bitacora_en_postgresql(repo):
    from sibi.modelo import bd

    carpeta = repo.landmarks / "estaticas" / "A"
    carpeta.mkdir(parents=True)
    np.save(carpeta / "P01.npy", np.zeros((3, 63), np.float32))
    repo.registrar("admin", "Inició sesión", accion="iniciar_sesion")
    repo.poner_estado("A", "inactiva", "admin")
    assert repo.inactivas() == {"A"} and repo.senas()[0]["estado"] == "inactiva"
    assert repo.subir_version("A") == 2
    repo.renombrar_sena("A", "B", "estaticas", "admin")
    assert repo.senas()[0]["glosa"] == "B" and repo.senas()[0]["version"] == 2
    repo.archivar_sena("B", "estaticas", "admin", "prueba")
    assert repo.senas() == []
    b = repo.bitacora()
    assert [e["accion"] for e in b] == ["eliminar", "modificar", "desactivar", "iniciar_sesion"]
    assert b[0]["mensaje"] == "Eliminó la seña «B» · motivo: prueba" and b[0]["glosa"] == "B"
    repo.registrar("nadie", "sin usuario")  # se ignora: id_usuario es obligatorio
    with bd.conectar(DSN) as con:
        tipo, estado, fecha, cat = con.execute(
            """SELECT s.tipo, s.estado, s.fecha_archivado IS NOT NULL, c.nombre
                 FROM sena s JOIN categoria c USING (id_categoria)""").fetchone()
        assert (tipo, estado, fecha, cat) == ("estatica", "archivada", True, "Alfabeto")
        assert con.execute("SELECT count(*) FROM bitacora_entrenamiento").fetchone()[0] == 4


def test_migrar_desde_sistema_json(repo, tmp_path):
    import importlib.util
    from pathlib import Path

    from sibi.modelo.repositorio import Repositorio

    viejo = Repositorio(tmp_path / "viejo")
    viejo.crear_usuario("Luis", "luis", "docente", "777", ci="777", vence="2027-01")
    viejo.poner_estado("C", "rechazada", "admin", "no alcanzó los umbrales")
    ruta = Path(__file__).resolve().parents[1] / "scripts" / "migrar_json_a_bd.py"
    spec = importlib.util.spec_from_file_location("migrar", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    c = mod.migrar(DSN, viejo.archivo, tmp_path / "datos")
    assert c == {"usuarios": 1, "omitidos": 1, "senas": 1, "bitacora": 1}
    luis = repo.autenticar("luis", "777", "docente")  # contraseña pbkdf2 conservada
    assert luis.vence == "2027-01"
    assert next(u for u in repo.usuarios() if u.usuario == "luis").hash.startswith("$2b$")  # ya en bcrypt
    assert repo.inactivas() == {"C"}
    assert repo.bitacora()[0]["mensaje"].startswith("Cambió «C» a rechazada")
