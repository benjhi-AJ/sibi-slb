"""Acceso a PostgreSQL + pgvector (esquema en db/esquema.sql).

Usa psycopg 3. La conexión se toma de la configuración (``bd_dsn``) o de la
variable de entorno ``SIBI_BD``, por ejemplo::

    postgresql://postgres:clave@localhost:5432/sibi_lsb
"""
from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]


def conectar(dsn: str):
    import psycopg

    return psycopg.connect(dsn, connect_timeout=3)


def crear_esquema(dsn: str) -> None:
    """Crea las tablas (si no existen), aplica db/migraciones y carga los datos iniciales."""
    db = RAIZ_REPO / "db"
    with conectar(dsn) as con:
        existe = con.execute("SELECT to_regclass('public.sena')").fetchone()[0]
        if not existe:
            con.execute((db / "esquema.sql").read_text(encoding="utf-8"))
        for migracion in sorted((db / "migraciones").glob("*.sql")):
            con.execute(migracion.read_text(encoding="utf-8"))
        con.execute((db / "semillas.sql").read_text(encoding="utf-8"))


def glosas_con_video(con) -> dict[str, tuple[int, str]]:
    """{glosa: (id_sena, ruta_video)} de las señas activas que tienen video."""
    filas = con.execute(
        """SELECT s.glosa, s.id_sena, v.ruta_archivo
             FROM sena s JOIN video_sena v ON v.id_sena = s.id_sena
            WHERE s.estado = 'activa'
            ORDER BY v.id_video"""
    ).fetchall()
    res: dict[str, tuple[int, str]] = {}
    for glosa, id_sena, ruta in filas:
        res.setdefault(glosa, (id_sena, ruta))
    return res


def buscar_por_embedding(con, embedding, limite: int = 1) -> list[tuple[int, str, str, float]]:
    """Seña más parecida por similitud coseno (RF-10). Devuelve (id, glosa, ruta, similitud)."""
    vector = "[" + ",".join(f"{v:.6f}" for v in embedding) + "]"
    return con.execute(
        """SELECT s.id_sena, s.glosa, v.ruta_archivo, 1 - (e.embedding <=> %s::vector) AS similitud
             FROM embedding_sena e
             JOIN sena s ON s.id_sena = e.id_sena AND s.estado = 'activa'
             JOIN LATERAL (SELECT ruta_archivo FROM video_sena WHERE id_sena = s.id_sena
                           ORDER BY id_video LIMIT 1) v ON true
            ORDER BY e.embedding <=> %s::vector
            LIMIT %s""",
        (vector, vector, limite),
    ).fetchall()


def registrar_traduccion(con, direccion: str, entrada: str, salida: str, confianza: float | None,
                         tiempo_ms: int, id_sena: int | None = None) -> None:
    """Historial de traducciones (RF-13). ``direccion``: 'A' (LSB->texto) o 'B' (texto->LSB)."""
    con.execute(
        """INSERT INTO historial_traduccion
               (id_sena, direccion, entrada, salida, similitud_o_confianza, tiempo_respuesta_ms)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (id_sena, direccion, entrada, salida, confianza, tiempo_ms),
    )
