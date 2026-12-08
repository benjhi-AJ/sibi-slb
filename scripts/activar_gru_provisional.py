"""Activa la GRU candidata como modelo PROVISIONAL de demostración y la registra en PostgreSQL.

    python scripts\\segmentar_dinamicas.py --origen "E:\\fotos LSB"
    python scripts\\entrenar.py --tipo dinamicas --no-activar
    python scripts\\activar_gru_provisional.py

Se usa mientras las señas con movimiento solo tienen videos de UNA persona:
la exactitud se midió con repeticiones no vistas de esa misma persona, por eso
NO vale como evidencia de RNF-03. La versión queda marcada como provisional
en ``modelos/gru.json`` y en ``version_modelo.observacion``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

from sibi.config import Configuracion  # noqa: E402
from sibi.modelo import entrenamiento as en  # noqa: E402
from sibi.modelo.repositorio import Repositorio  # noqa: E402

OBSERVACION = ("PROVISIONAL (demostración): entrenada con videos de una sola persona; la partición es por "
               "repetición, no por personas, así que su exactitud NO evalúa RNF-03. Reemplazar cuando haya "
               "al menos 5 personas capturadas desde Entrenar.")


def main() -> int:
    modelos = RAIZ_REPO / "modelos"
    candidato = modelos / "gru_candidato.json"
    if not candidato.exists():
        print("No hay GRU candidata: ejecute antes scripts\\entrenar.py --tipo dinamicas --no-activar")
        return 1
    info = json.loads(candidato.read_text(encoding="utf-8"))
    info["provisional"] = True
    info["observacion"] = OBSERVACION
    info["particion"] = "por repetición (una sola persona, V01)"
    candidato.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    en.activar_candidato(modelos, "dinamicas")

    cfg = Configuracion.cargar()
    if cfg.bd_dsn:  # columna nueva en bases creadas antes
        try:
            from sibi.modelo import bd

            with bd.conectar(cfg.bd_dsn) as con:
                con.execute('ALTER TABLE version_modelo ADD COLUMN IF NOT EXISTS observacion text')
        except Exception as e:  # sin conexión: el cambio queda pendiente en el repositorio
            print(f"Aviso: no se pudo actualizar la tabla version_modelo ({e})")
    repo = Repositorio(dsn=cfg.bd_dsn)
    repo.registrar_version("gru", "admin")
    repo.registrar("admin", f"Activó la GRU v{info.get('version', 1)} PROVISIONAL (videos de una persona)")
    estado = "guardada en PostgreSQL" if repo.en_linea and not repo.pendientes else "pendiente de guardar en la base"
    exactitud = info.get("metricas", {}).get("exactitud_prueba", 0.0)
    print(f"GRU v{info.get('version', 1)} activa (provisional), exactitud con repeticiones no vistas "
          f"{exactitud:.1%}; versión {estado}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
