"""Configura PostgreSQL para SIBI-SLB y pasa ahí los datos locales.

Pasos que hace (se puede ejecutar varias veces sin duplicar nada):

1. Pide la contraseña del usuario de PostgreSQL SIN mostrarla en pantalla y
   la guarda en el archivo estándar de PostgreSQL (pgpass.conf en
   %APPDATA%\\postgresql), no en el código ni en config.json.
2. Crea la base ``sibi_lsb`` si no existe y sus tablas (db/esquema.sql +
   db/ajustes_app.sql + db/semillas.sql). Si no está pgvector, sigue sin él.
3. Pasa a la base los usuarios, el estado de las señas y la bitácora de
   datos/sistema.json, registra cada archivo de landmarks (seña, código
   anónimo y partición) y los videos/imágenes de la traducción texto -> seña.
4. Guarda la conexión en la configuración: la app usará PostgreSQL al abrirse.

    python scripts\\configurar_postgres.py
    python scripts\\configurar_postgres.py --usuario postgres --puerto 5432 --base sibi_lsb
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

from sibi.config import Configuracion  # noqa: E402


def archivo_pgpass() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "postgresql" / "pgpass.conf"
    return Path.home() / ".pgpass"


def guardar_pgpass(host: str, puerto: int, usuario: str, clave: str) -> Path:
    """Agrega o reemplaza la línea host:puerto:*:usuario:clave."""
    ruta = archivo_pgpass()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    esc = clave.replace("\\", "\\\\").replace(":", "\\:")
    prefijo = f"{host}:{puerto}:*:{usuario}:"
    lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
    lineas = [x for x in lineas if not x.startswith(prefijo)] + [prefijo + esc]
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    if os.name != "nt":
        ruta.chmod(0o600)
    return ruta


def detectar_puerto(host: str) -> int:
    """Primer puerto (5432 a 5435) donde responde un servidor (cualquier versión: 16, 17, 18...)."""
    import socket

    for puerto in (5432, 5433, 5434, 5435):
        try:
            with socket.create_connection((host, puerto), timeout=1.5):
                return puerto
        except OSError:
            continue
    return 0


def principal() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--puerto", type=int, default=0,
                   help="Puerto de PostgreSQL. Si no se indica, se busca en 5432, 5433, 5434 y 5435")
    p.add_argument("--usuario", default="postgres")
    p.add_argument("--base", default="sibi_lsb")
    p.add_argument("--sin-clave", action="store_true", help="No pedir contraseña (ya está en pgpass)")
    p.add_argument("--embeddings", action="store_true",
                   help="Calcular los embeddings Sentence-BERT de las palabras con video (requiere el paquete)")
    a = p.parse_args()

    try:
        import psycopg  # noqa: F401
    except ImportError:
        print("Falta el paquete psycopg. Ejecute: .venv\\Scripts\\pip install \"psycopg[binary]\"")
        return 1
    from sibi.modelo import bd
    from sibi.modelo.repositorio import Repositorio
    from sibi.modelo.repositorio_pg import RepositorioPG, copiar_desde_json
    from sibi.modelo.videoteca import Videoteca

    if not a.puerto:
        a.puerto = detectar_puerto(a.host)
        if not a.puerto:
            print("No se encontró PostgreSQL escuchando en los puertos 5432 a 5435.")
            print("Abra «Servicios» (Windows + R, services.msc), inicie «postgresql-x64-NN» (16, 17 o 18)")
            print("y revise la línea «port =» de C:\\Program Files\\PostgreSQL\\NN\\data\\postgresql.conf.")
            return 1
        print(f"PostgreSQL encontrado en el puerto {a.puerto}.")
    dsn = f"postgresql://{a.usuario}@{a.host}:{a.puerto}/{a.base}"
    if not a.sin_clave:
        print(f"Contraseña del usuario «{a.usuario}» de PostgreSQL (la que puso al instalarlo).")
        print("Al escribir no se ve nada: es normal. Presione Enter al terminar.")
        clave = getpass.getpass("Contraseña: ")
        ruta = guardar_pgpass(a.host, a.puerto, a.usuario, clave)
        print(f"  Guardada en {ruta} (archivo estándar de PostgreSQL, solo en esta computadora).")

    print("\n1) Conectando y creando la base de datos…")
    try:
        creada = bd.crear_base(dsn)
    except Exception as e:
        texto = str(e)
        print(f"  No se pudo conectar: {texto.strip()}")
        if "password" in texto.lower() or "contrase" in texto.lower():
            print("  La contraseña no es correcta. Vuelva a ejecutar este programa.")
        elif "refused" in texto.lower() or "rechaz" in texto.lower():
            print("  PostgreSQL no está encendido. Abra «Servicios» de Windows e inicie «postgresql-x64-NN» (16, 17 o 18).")
        return 1
    print(f"  Base «{a.base}» {'creada' if creada else 'ya existía'}.")

    print("2) Creando las tablas…")
    info = bd.crear_esquema(dsn)
    print(f"  Tablas {'creadas' if info['creada'] else 'actualizadas'}."
          + ("" if info["pgvector"] else " (Sin pgvector: la búsqueda por significado se hará en Python.)"))

    print("3) Pasando los datos locales a PostgreSQL…")
    local = Repositorio()
    pg = RepositorioPG(dsn)
    res = copiar_desde_json(local, pg)
    print(f"  Usuarios nuevos: {res['usuarios']} · estados de señas: {res['senas']} · eventos de bitácora: {res['bitacora']}")
    config = Configuracion.cargar()
    videoteca = Videoteca(Path(config.carpeta_videos))
    pg.sincronizar_videos(videoteca.entradas())
    with bd.conectar(dsn) as con:
        n_muestras, n_filas = con.execute("SELECT count(*), coalesce(sum(n_muestras), 0) FROM muestra_dataset").fetchone()
        n_videos = con.execute("SELECT count(*) FROM video_sena").fetchone()[0]
        n_senas = con.execute("SELECT count(*) FROM sena").fetchone()[0]
    print(f"  Señas: {n_senas} · archivos de landmarks: {n_muestras} ({n_filas} muestras) · videos/imágenes: {n_videos}")

    if a.embeddings:
        print("4) Calculando embeddings Sentence-BERT de las palabras con video…")
        calcular_embeddings(dsn, videoteca, info["pgvector"])

    config.bd_dsn = dsn
    config.guardar()
    print(f"\nListo. La app usará PostgreSQL ({dsn}). Ábrala con abrir_app.bat.")
    print("El archivo datos\\sistema.json queda como copia de respaldo; ya no se modifica.")
    return 0


def calcular_embeddings(dsn: str, videoteca, pgvector: bool) -> None:
    from sibi.modelo import bd
    from sibi.modelo.traductor_texto import MODELO_SBERT

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print("  Falta sentence-transformers: .venv\\Scripts\\pip install -r requirements-opcional.txt")
        return
    modelo = SentenceTransformer(MODELO_SBERT)
    palabras = videoteca.palabras()
    if not palabras:
        print("  Aún no hay palabras con video.")
        return
    textos = [", ".join([e.glosa.lower(), *[s.lower() for s in e.sinonimos]]) for e in palabras]
    vectores = modelo.encode(textos, normalize_embeddings=True)
    with bd.conectar(dsn) as con:
        for e, v in zip(palabras, vectores):
            valor = "[" + ",".join(f"{x:.6f}" for x in v) + "]"
            tipo = "vector" if pgvector else "real[]"
            if not pgvector:
                valor = "{" + valor[1:-1] + "}"
            con.execute(
                f"""INSERT INTO embedding_sena (id_sena, embedding, modelo_sbert)
                    SELECT id_sena, %s::{tipo}, %s FROM sena WHERE glosa = %s
                    ON CONFLICT (id_sena) DO UPDATE SET embedding = EXCLUDED.embedding,
                                                        modelo_sbert = EXCLUDED.modelo_sbert""",
                (valor, MODELO_SBERT, e.glosa))
    print(f"  {len(palabras)} embeddings guardados.")


if __name__ == "__main__":
    sys.exit(principal())
