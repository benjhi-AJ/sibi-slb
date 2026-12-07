"""Pruebas con un PostgreSQL real. Se saltan si no se define SIBI_BD_PRUEBA, por ejemplo:

    set SIBI_BD_PRUEBA=postgresql://postgres:CLAVE@localhost:5432/sibi_prueba
"""
import json
import os

import numpy as np
import pytest

DSN = os.environ.get("SIBI_BD_PRUEBA")
pytestmark = pytest.mark.skipif(not DSN, reason="sin SIBI_BD_PRUEBA")


@pytest.fixture()
def bd_limpia():
    import psycopg
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    from sibi.modelo import bd

    nombre = conninfo_to_dict(DSN)["dbname"]
    with psycopg.connect(make_conninfo(DSN, dbname="postgres"), autocommit=True) as con:
        con.execute(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)')
    assert bd.crear_base(DSN) is True
    info = bd.crear_esquema(DSN)
    assert info["creada"]
    bd.crear_esquema(DSN)  # se puede ejecutar dos veces
    return DSN


def _datos(tmp_path):
    datos = tmp_path / "datos"
    for sena in ("A", "B"):
        d = datos / "landmarks" / "estaticas" / sena
        d.mkdir(parents=True)
        for p in ("P01", "P02", "C01"):
            np.save(d / f"{p}.npy", np.zeros((4, 63), np.float32))
    (datos / "landmarks" / "particion.json").write_text(json.dumps(
        {"entrenamiento": ["P01"], "validacion": [], "prueba": ["P02"]}))
    return datos


def test_usuarios_senas_bitacora_y_muestras(bd_limpia, tmp_path):
    from sibi.modelo.repositorio_pg import RepositorioPG

    datos = _datos(tmp_path)
    r = RepositorioPG(bd_limpia, datos, tmp_path / "modelos")
    assert r.autenticar("admin", "admin123", "administrador").rol == "administrador"
    u = r.crear_usuario("Ana Pérez", "ana", "docente", contrasena="1234567", ci="1234567", vence="2027-05")
    assert r.autenticar("ana", "1234567", "docente").ci == "1234567"
    with pytest.raises(ValueError):
        r.autenticar("ana", "1234567", "administrador")
    r.actualizar_usuario(u.id, activo=False, correo="ana@inst.edu.bo")
    with pytest.raises(ValueError, match="desactivada"):
        r.autenticar("ana", "1234567", "docente")

    senas = {s["glosa"]: s for s in r.senas()}
    assert senas["A"]["muestras"] == 12 and senas["A"]["personas"] == 3
    r.poner_estado("B", "inactiva", "admin")
    assert r.inactivas() == {"B"}
    assert r.subir_version("A") == 2
    r.renombrar_sena("B", "BB", "estaticas", "admin")
    r.archivar_sena("BB", "estaticas", "admin", "prueba")
    assert "BB" not in {s["glosa"] for s in r.senas()}
    assert any("Eliminó la seña «BB»" in b["mensaje"] for b in r.bitacora())

    from sibi.modelo import bd

    with bd.conectar(bd_limpia) as con:
        filas = dict(con.execute("SELECT participante_anonimo, particion FROM muestra_dataset m "
                                 "JOIN sena s USING (id_sena) WHERE s.glosa = 'A'").fetchall())
    assert filas == {"P01": "entrenamiento", "P02": "prueba", "C01": "entrenamiento"}


def test_copiar_desde_json(bd_limpia, tmp_path):
    from sibi.modelo.repositorio import Repositorio
    from sibi.modelo.repositorio_pg import RepositorioPG, copiar_desde_json

    datos = _datos(tmp_path)
    js = Repositorio(datos, tmp_path / "modelos")
    js.crear_usuario("Luis", "luis", "docente", contrasena="999", ci="999")
    js.actualizar_usuario(1, nombres="Administrador")
    js.poner_estado("B", "inactiva", "admin")
    pg = RepositorioPG(bd_limpia, datos, tmp_path / "modelos")
    res = copiar_desde_json(js, pg)
    assert res["usuarios"] == 1 and res["senas"] == 1
    assert pg.autenticar("luis", "999", "docente").nombres == "Luis"
    assert pg.inactivas() == {"B"}
    assert copiar_desde_json(js, pg)["bitacora"] == 0  # no duplica
