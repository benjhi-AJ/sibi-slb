"""Prepara PostgreSQL para SIBI-LSB (se ejecuta UNA vez, con configurar_bd.bat).

1. Pide la contraseña del superusuario «postgres» (la que se puso al instalar
   PostgreSQL). Se escribe sin que se vea y no se guarda en ningún lado.
2. Crea el usuario propio de la aplicación «sibi_app» con una contraseña aleatoria
   y la base de datos «sibi_lsb», de la que es dueño. Así la app nunca usa al
   superusuario (principio de mínimo privilegio).
3. Crea las tablas (db/esquema.sql). Si la extensión pgvector está instalada, los
   embeddings usan vector(768); si no, real[] (db/esquema_embedding_simple.sql).
4. Guarda la conexión de «sibi_app» en la configuración local del equipo
   (%APPDATA%\\SIBI-LSB\\config.json), que no se sube a GitHub.
5. Carga los datos actuales (scripts/cargar_datos_bd.py).

    .venv\\Scripts\\python scripts\\configurar_bd.py
    .venv\\Scripts\\python scripts\\configurar_bd.py --recrear     # borra y vuelve a crear la base
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # para importar cargar_datos_bd

from sibi.config import Configuracion  # noqa: E402

BASE = "sibi_lsb"
ROL = "sibi_app"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--puerto", type=int, default=None,
                   help="Por defecto se detecta: 5432 o, si no responde, 5433 (cuando hay dos versiones instaladas)")
    p.add_argument("--superusuario", default="postgres")
    p.add_argument("--recrear", action="store_true", help="Borra la base sibi_lsb y la crea de nuevo (pierde sus datos)")
    a = p.parse_args(argv)

    import psycopg
    from psycopg import sql

    print("=== SIBI-LSB: configuración de PostgreSQL ===\n")
    if a.puerto is None:
        import socket

        for puerto in (5432, 5433, 5434):
            with socket.socket() as s:
                s.settimeout(1)
                if s.connect_ex((a.host, puerto)) == 0:
                    a.puerto = puerto
                    break
        if a.puerto is None:
            print("No se encontró PostgreSQL en los puertos 5432 a 5434. Revise que el servicio esté iniciado.")
            return 1
        print(f"PostgreSQL encontrado en el puerto {a.puerto}.")
    clave_super = getpass.getpass(f"Contraseña del usuario «{a.superusuario}» de PostgreSQL (no se verá al escribir): ")
    try:
        admin = psycopg.connect(host=a.host, port=a.puerto, user=a.superusuario, password=clave_super,
                                dbname="postgres", autocommit=True, connect_timeout=5)
    except Exception as e:
        texto = str(e)
        if "password" in texto.lower() or "contrase" in texto.lower() or "autentific" in texto.lower():
            print("\nLa contraseña no es correcta. Es la que se eligió al instalar PostgreSQL.")
            print("Si no la recuerda, vea la sección «Olvidé la contraseña de postgres» en db\\LEEME_BD.md.")
        else:
            print(f"\nNo se pudo conectar a PostgreSQL en {a.host}:{a.puerto}: {texto}")
            print("Revise que el servicio «postgresql-x64-16» esté iniciado (Servicios de Windows).")
        return 1

    clave_app = secrets.token_urlsafe(24)
    with admin:
        version = admin.execute("SHOW server_version").fetchone()[0]
        print(f"Conectado a PostgreSQL {version}.")
        existe_rol = admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (ROL,)).fetchone()
        accion = "ALTER" if existe_rol else "CREATE"
        admin.execute(sql.SQL(accion + " ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(ROL), sql.Literal(clave_app)))
        print(f"Usuario de la aplicación «{ROL}»: {'contraseña renovada' if existe_rol else 'creado'}.")

        existe_bd = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (BASE,)).fetchone()
        if existe_bd and a.recrear:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(BASE)))
            existe_bd = None
            print(f"Base «{BASE}» borrada (--recrear).")
        if not existe_bd:
            admin.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                sql.Identifier(BASE), sql.Identifier(ROL)))
            print(f"Base de datos «{BASE}» creada.")
        else:
            admin.execute(sql.SQL("ALTER DATABASE {} OWNER TO {}").format(sql.Identifier(BASE), sql.Identifier(ROL)))
            print(f"La base «{BASE}» ya existía: se conserva.")

    # pgvector solo lo puede activar el superusuario
    with psycopg.connect(host=a.host, port=a.puerto, user=a.superusuario, password=clave_super, dbname=BASE,
                         autocommit=True) as con:
        hay_pgvector = bool(con.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'").fetchone())
        if hay_pgvector:
            con.execute("CREATE EXTENSION IF NOT EXISTS vector")
        con.execute(sql.SQL("ALTER SCHEMA public OWNER TO {}").format(sql.Identifier(ROL)))
    del clave_super

    dsn = f"postgresql://{ROL}:{clave_app}@{a.host}:{a.puerto}/{BASE}"
    with psycopg.connect(dsn, autocommit=True) as con:
        vieja = con.execute("""SELECT 1 FROM information_schema.tables WHERE table_name = 'sena'
                               AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                                               WHERE table_name = 'sena' AND column_name = 'version')""").fetchone()
        if vieja:
            print("\nLa base sibi_lsb tiene tablas de una versión anterior del esquema.")
            print("Ejecute de nuevo con --recrear para crearla desde cero (configurar_bd.bat --recrear).")
            return 1
        con.execute((RAIZ_REPO / "db" / "esquema.sql").read_text(encoding="utf-8"))
        variante = "esquema_embedding_pgvector.sql" if hay_pgvector else "esquema_embedding_simple.sql"
        con.execute((RAIZ_REPO / "db" / variante).read_text(encoding="utf-8"))
        con.execute((RAIZ_REPO / "db" / "semillas.sql").read_text(encoding="utf-8"))
        tablas = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY 1")]
    print(f"Tablas listas ({len(tablas)}): {', '.join(tablas)}")
    print("Embeddings: " + ("pgvector (vector 768)" if hay_pgvector else
                            "real[] sin pgvector (la similitud se calcula en Python)"))

    config = Configuracion.cargar()
    config.bd_dsn = dsn
    config.guardar()
    print("\nConexión guardada en la configuración local del equipo.\n")
    import cargar_datos_bd

    if cargar_datos_bd.main(["--dsn", dsn]) != 0:
        return 1
    print("\nListo. La base de datos sibi_lsb está creada y con los datos actuales.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
