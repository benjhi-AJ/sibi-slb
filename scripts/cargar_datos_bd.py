"""Pasa a PostgreSQL los datos que la app guarda hoy en archivos.

Origen (no se modifica)                       ->  Tabla
datos/sistema.json  (usuarios)                ->  usuario (rol)
datos/landmarks/<tipo>/<SEÑA>/ + sistema.json ->  sena (categoria, estado, versión)
datos/landmarks/muestras.csv + particion.json ->  muestra_dataset
datos/videos_lsb/ + elegidas.csv              ->  video_sena
modelos/mlp.json, gru.json (y *_anterior)     ->  version_modelo, metrica_clase
datos/sistema.json  (bitácora)                ->  bitacora_entrenamiento (solo si está vacía)

Se puede ejecutar varias veces: actualiza lo que existe y no duplica. Solo se
guardan RUTAS a los .npy, imágenes y modelos; los archivos siguen en el disco.

    .venv\\Scripts\\python scripts\\cargar_datos_bd.py
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

from sibi.config import Configuracion  # noqa: E402
from sibi.modelo import dataset as ds  # noqa: E402

ITERACIONES_PBKDF2 = 200_000  # las mismas de sibi/modelo/repositorio.py
EXT_SENA = {".webp", ".png", ".jpg", ".jpeg", ".mp4", ".avi", ".mov", ".mkv", ".webm"}


def categoria_de(glosa: str) -> str:
    if glosa.isdigit():
        return "Números"
    if len(glosa) <= 2 or glosa in ("CH", "LL", "RR"):
        return "Alfabeto"
    return "Frases"


def accion_de(mensaje: str) -> str:
    m = mensaje.lower()
    for clave, accion in (("sesión", "sesion"), ("entrenamiento", "capturar"), ("eliminó", "eliminar"),
                          ("restauró", "restaurar"), ("aprob", "aprobar"), ("inactiva", "desactivar"),
                          ("cre", "crear")):
        if clave in m:
            return accion
    return "otro"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dsn", default=None, help="Por defecto, la conexión guardada por configurar_bd.py")
    p.add_argument("--datos", type=Path, default=RAIZ_REPO / "datos")
    p.add_argument("--modelos", type=Path, default=RAIZ_REPO / "modelos")
    a = p.parse_args(argv)
    dsn = a.dsn or Configuracion.cargar().bd_dsn

    import psycopg

    sistema = json.loads((a.datos / "sistema.json").read_text(encoding="utf-8"))
    landmarks = a.datos / "landmarks"
    try:
        con = psycopg.connect(dsn, connect_timeout=5)
    except Exception as e:
        print(f"No se pudo conectar a la base de datos: {e}\nEjecute primero configurar_bd.bat.")
        return 1
    resumen = {}
    with con, con.cursor() as cur:
        roles = dict(cur.execute("SELECT nombre, id_rol FROM rol").fetchall())
        categorias = dict(cur.execute("SELECT nombre, id_categoria FROM categoria").fetchall())

        # --- usuarios -------------------------------------------------------------
        ids_usuario: dict[str, int] = {}
        for u in sistema.get("usuarios", []):
            hash_ = f"pbkdf2_sha256${ITERACIONES_PBKDF2}${u['sal']}${u['hash']}"
            fila = cur.execute(
                """INSERT INTO usuario (id_rol, nombres, usuario, ci, correo_institucional, hash_contrasena,
                                        respaldo_acreditacion, certificado_vence, activo)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (usuario) DO UPDATE SET
                     id_rol = EXCLUDED.id_rol, nombres = EXCLUDED.nombres, ci = EXCLUDED.ci,
                     correo_institucional = EXCLUDED.correo_institucional, hash_contrasena = EXCLUDED.hash_contrasena,
                     respaldo_acreditacion = EXCLUDED.respaldo_acreditacion,
                     certificado_vence = EXCLUDED.certificado_vence, activo = EXCLUDED.activo
                   RETURNING id_usuario""",
                (roles[u["rol"]], u["nombres"], u["usuario"], u.get("ci", ""), u.get("correo", ""), hash_,
                 u.get("certificado") or None, u.get("vence") or None, u.get("activo", True))).fetchone()
            ids_usuario[u["usuario"]] = fila[0]
        admin = next(ids_usuario[u["usuario"]] for u in sistema["usuarios"] if u["rol"] == "administrador")
        resumen["usuarios"] = len(ids_usuario)

        # --- señas ----------------------------------------------------------------
        glosas: dict[str, str] = {}  # glosa -> tipo
        for carpeta, tipo in (("estaticas", "estatica"), ("dinamicas", "dinamica")):
            for d in sorted((landmarks / carpeta).glob("*")) if (landmarks / carpeta).exists() else []:
                if d.is_dir() and not d.name.startswith("_"):  # «_nada» no es una seña
                    glosas[d.name] = tipo
        videos = a.datos / "videos_lsb"
        for archivo in sorted(videos.glob("*")) if videos.exists() else []:
            if archivo.suffix.lower() in EXT_SENA:
                glosas.setdefault(archivo.stem, "dinamica" if archivo.suffix.lower() in (".mp4", ".avi", ".mov",
                                                                                      ".mkv", ".webm") else "estatica")
        ids_sena: dict[str, int] = {}
        for glosa, tipo in sorted(glosas.items()):
            meta = sistema.get("senas", {}).get(glosa, {})
            fila = cur.execute(
                """INSERT INTO sena (id_categoria, id_usuario_creador, glosa, tipo, estado, version, motivo_eliminacion)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (glosa) DO UPDATE SET tipo = EXCLUDED.tipo, estado = EXCLUDED.estado,
                     version = EXCLUDED.version, motivo_eliminacion = EXCLUDED.motivo_eliminacion
                   RETURNING id_sena""",
                (categorias[categoria_de(glosa)], admin, glosa, tipo, meta.get("estado", "activa"),
                 meta.get("version", 1), meta.get("motivo"))).fetchone()
            ids_sena[glosa] = fila[0]
        resumen["señas"] = len(ids_sena)

        # --- muestras (identificadores de los landmarks) ---------------------------
        particion = json.loads((landmarks / "particion.json").read_text(encoding="utf-8")) \
            if (landmarks / "particion.json").exists() else {}
        n = 0
        registro = landmarks / "muestras.csv"
        if registro.exists():
            with open(registro, encoding="utf-8") as f:
                filas = list(csv.DictReader(f))
            nuevas_por_sena: dict[str, list[str]] = {}
            for r in filas:
                codigo = r["participante"]
                if not any(codigo in lista for lista in particion.values()):
                    lista = nuevas_por_sena.setdefault(r["glosa"], [])
                    if codigo not in lista:
                        lista.append(codigo)
            for r in filas:
                if r["glosa"] not in ids_sena:
                    continue
                codigo = r["participante"]
                idx = nuevas_por_sena.get(r["glosa"], []).index(codigo) if codigo in nuevas_por_sena.get(r["glosa"], []) else 0
                cur.execute(
                    """INSERT INTO muestra_dataset (id_sena, id_usuario, origen, ruta_npy, fila_inicio, fila_fin,
                                                    particion, participante_anonimo, fecha_captura)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (ruta_npy, fila_inicio) DO UPDATE SET fila_fin = EXCLUDED.fila_fin,
                         particion = EXCLUDED.particion""",
                    (ids_sena[r["glosa"]], ids_usuario.get(r["usuario"]), r["origen"], r["ruta_npy"],
                     int(r["fila_inicio"]), int(r["fila_fin"]), ds.particion_de(codigo, particion, idx), codigo,
                     r["fecha_captura"]))
                n += 1
        resumen["lotes de muestras"] = n

        # --- material para la traducción texto -> seña ------------------------------
        elegidas = {}
        if (videos / "elegidas.csv").exists():
            with open(videos / "elegidas.csv", encoding="utf-8") as f:
                elegidas = {r["sena"]: r for r in csv.DictReader(f)}
        n = 0
        for archivo in sorted(videos.glob("*")) if videos.exists() else []:
            if archivo.suffix.lower() not in EXT_SENA or archivo.stem not in ids_sena:
                continue
            e = elegidas.get(archivo.stem, {})
            duracion = None
            if archivo.suffix.lower() == ".mp4":
                import cv2

                cap = cv2.VideoCapture(str(archivo))
                if cap.get(cv2.CAP_PROP_FPS):
                    duracion = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS) * 1000)
                cap.release()
            else:
                duracion = 1200
            ruta = archivo.relative_to(RAIZ_REPO).as_posix()
            cur.execute("DELETE FROM video_sena WHERE id_sena = %s AND ruta_archivo <> %s",
                        (ids_sena[archivo.stem], ruta))  # una sola muestra por seña
            cur.execute(
                """INSERT INTO video_sena (id_sena, ruta_archivo, formato, duracion_ms, archivo_origen, probabilidad_mlp)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (id_sena, ruta_archivo) DO UPDATE SET formato = EXCLUDED.formato,
                     duracion_ms = EXCLUDED.duracion_ms, archivo_origen = EXCLUDED.archivo_origen,
                     probabilidad_mlp = EXCLUDED.probabilidad_mlp""",
                (ids_sena[archivo.stem], ruta, archivo.suffix.lower().lstrip("."), duracion,
                 e.get("archivo_origen") or None, float(e["prob_mlp"]) if e.get("prob_mlp") else None))
            n += 1
        resumen["material texto→seña"] = n

        # --- versiones de modelos y métricas por seña -------------------------------
        n = 0
        for nombre, tipo in (("mlp", "MLP"), ("gru", "GRU")):
            for sufijo, activa in (("", True), ("_anterior", False)):
                meta = a.modelos / f"{nombre}{sufijo}.json"
                if not meta.exists():
                    continue
                info = json.loads(meta.read_text(encoding="utf-8"))
                res = info.get("resultado", {})
                fila = cur.execute(
                    """INSERT INTO version_modelo (id_usuario_aprobador, tipo_modelo, numero, ruta_keras,
                                                   exactitud_global, exactitud_clases_previas, activa)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (tipo_modelo, numero) DO UPDATE SET ruta_keras = EXCLUDED.ruta_keras,
                         exactitud_global = EXCLUDED.exactitud_global, activa = EXCLUDED.activa
                       RETURNING id_version""",
                    (admin, tipo, info.get("version", 1), meta.with_suffix(".keras").relative_to(RAIZ_REPO).as_posix(),
                     info["metricas"]["exactitud_prueba"], res.get("previas_nuevo"), activa)).fetchone()
                for m in info["metricas"].get("por_clase", []):
                    if m["sena"] in ids_sena:
                        cur.execute(
                            """INSERT INTO metrica_clase (id_version, id_sena, precision, exhaustividad, f1, soporte)
                               VALUES (%s, %s, %s, %s, %s, %s)
                               ON CONFLICT (id_version, id_sena) DO UPDATE SET precision = EXCLUDED.precision,
                                 exhaustividad = EXCLUDED.exhaustividad, f1 = EXCLUDED.f1, soporte = EXCLUDED.soporte""",
                            (fila[0], ids_sena[m["sena"]], m["precision"], m["exhaustividad"], m["f1"], m["soporte"]))
                n += 1
        resumen["versiones de modelo"] = n

        # --- bitácora (solo la primera vez) -----------------------------------------
        n = 0
        if not cur.execute("SELECT 1 FROM bitacora_entrenamiento LIMIT 1").fetchone():
            anio = datetime.now().year
            for b in reversed(sistema.get("bitacora", [])):
                try:
                    fecha = datetime.strptime(f"{anio}/{b['fecha']}", "%Y/%d/%m %H:%M")
                except ValueError:
                    fecha = datetime.now()
                cur.execute("""INSERT INTO bitacora_entrenamiento (id_usuario, accion, detalle, fecha_hora)
                               VALUES (%s, %s, %s, %s)""",
                            (ids_usuario.get(b.get("usuario")), accion_de(b["mensaje"]), b["mensaje"], fecha))
                n += 1
        resumen["eventos de bitácora"] = n
    con.close()
    print("Datos cargados en PostgreSQL:")
    for k, v in resumen.items():
        print(f"  {k:<22}{v:>6}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
