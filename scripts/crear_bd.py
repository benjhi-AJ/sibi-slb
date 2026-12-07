"""Crea las tablas de SIBI-SLB en PostgreSQL y carga los datos iniciales.

    python scripts\\crear_bd.py --dsn postgresql://postgres:CLAVE@localhost:5432/sibi_lsb

Antes: crear la base vacía (``CREATE DATABASE sibi_lsb;``) e instalar pgvector.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sibi.config import Configuracion  # noqa: E402
from sibi.modelo import bd  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dsn", default=Configuracion.cargar().bd_dsn)
    a = p.parse_args()
    try:
        bd.crear_esquema(a.dsn)
    except Exception as e:
        print(f"No se pudo crear el esquema: {e}")
        if "vector" in str(e).lower():
            print("Falta la extensión pgvector. Vea la sección «Base de datos» del README.")
        return 1
    print("Base de datos lista.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
