"""Pasa usuarios, estado de las señas y bitácora de datos/sistema.json a PostgreSQL.

    python scripts\\migrar_json_a_bd.py --dsn postgresql://postgres:CLAVE@localhost:5432/sibi_lsb

Úselo una vez, después de ``scripts\\crear_bd.py``, si ya usó el programa sin base
de datos. Los usuarios que ya existen en la base no se tocan. Las contraseñas se
conservan y pasan a bcrypt la próxima vez que cada usuario inicie sesión. Al
terminar, el archivo se renombra a ``sistema.json.migrado`` para no importarlo dos veces.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sibi.config import Configuracion  # noqa: E402
from sibi.modelo import contrasenas  # noqa: E402
from sibi.modelo.repositorio import RAIZ_REPO, RepositorioBD  # noqa: E402


def migrar(dsn: str, archivo: Path, raiz_datos: Path | None = None) -> dict[str, int]:
    d = json.loads(archivo.read_text(encoding="utf-8"))
    repo = RepositorioBD(dsn, raiz_datos or archivo.parent)
    existentes = {u.usuario.lower() for u in repo.usuarios()}
    cuenta = {"usuarios": 0, "omitidos": 0, "senas": 0, "bitacora": 0}
    for u in d.get("usuarios", []):
        if u["usuario"].lower() in existentes:
            cuenta["omitidos"] += 1
            continue
        extra = {k: u.get(k) for k in ("ci", "correo", "vence", "certificado", "activo") if u.get(k) not in (None, "")}
        repo.crear_usuario(u["nombres"], u["usuario"], u["rol"],
                           hash_contrasena=contrasenas.desde_json(u["sal"], u["hash"]), **extra)
        cuenta["usuarios"] += 1
    admin = next(u.usuario for u in repo.usuarios("administrador"))
    for glosa, meta in d.get("senas", {}).items():
        valores = {k: meta[k] for k in ("estado", "motivo", "version") if k in meta}
        if valores:
            repo._poner_meta(glosa, admin, **valores)
            cuenta["senas"] += 1
    anio = datetime.now().year
    with repo._con() as con:
        for b in reversed(d.get("bitacora", [])):  # el archivo guarda primero lo más reciente
            id_usuario = repo._id_usuario(con, b.get("usuario", ""))
            if id_usuario is None:
                continue
            try:
                fecha = datetime.strptime(f"{b['fecha']} {anio}", "%d/%m %H:%M %Y")
            except (KeyError, ValueError):
                fecha = datetime.now()
            id_sena = repo._id_sena(con, b["glosa"], b["usuario"]) if b.get("glosa") else None
            con.execute("""INSERT INTO bitacora_entrenamiento (id_usuario, id_sena, accion, detalle, fecha_hora)
                           VALUES (%s, %s, %s, %s, %s)""",
                        (id_usuario, id_sena, (b.get("accion") or "otro")[:20], b.get("mensaje", ""), fecha))
            cuenta["bitacora"] += 1
    return cuenta


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dsn", default=Configuracion.cargar().bd_dsn)
    p.add_argument("--archivo", type=Path, default=RAIZ_REPO / "datos" / "sistema.json")
    a = p.parse_args()
    if not a.archivo.exists():
        print(f"No hay nada que migrar: no existe {a.archivo}.")
        return 0
    try:
        c = migrar(a.dsn, a.archivo)
    except Exception as e:
        print(f"No se pudo migrar: {e}")
        return 1
    a.archivo.rename(a.archivo.with_name(a.archivo.name + ".migrado"))
    print(f"Listo: {c['usuarios']} usuarios nuevos ({c['omitidos']} ya existían), {c['senas']} señas "
          f"y {c['bitacora']} eventos de bitácora. El archivo quedó como {a.archivo.name}.migrado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
