"""Repositorio sobre PostgreSQL (tablas de db/esquema.sql + db/ajustes_app.sql).

Misma interfaz que :class:`Repositorio` (JSON), así el Controlador no cambia:

* usuario                 administradores y entrenadores (contraseña PBKDF2-SHA256)
* sena                    estado, versión y motivo de cada seña
* muestra_dataset         un registro por archivo de landmarks (.npy) con la seña,
                          el código anónimo de la persona (P01, C01...) y su partición.
                          Las coordenadas siguen en los .npy: la base guarda la referencia.
* bitacora_entrenamiento  quién hizo qué y cuándo
* historial_traduccion    (lo escribe el Controlador con bd.registrar_traduccion)

Los modelos (.keras) y los videos siguen en disco; la base guarda sus rutas.
"""
from __future__ import annotations

import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np

from . import bd
from . import dataset as ds
from .repositorio import Repositorio, Usuario, _hash

ITERACIONES = 200_000


def empaquetar_hash(sal: str, hash_: str) -> str:
    return f"pbkdf2_sha256${ITERACIONES}${sal}${hash_}"


def desempaquetar_hash(valor: str) -> tuple[str, str]:
    partes = (valor or "").strip().split("$")
    if len(partes) == 4 and partes[0] == "pbkdf2_sha256":
        return partes[2], partes[3]
    return "", ""


def _categoria(glosa: str) -> str:
    if glosa.isdigit():
        return "Números"
    if len(glosa) <= 2 and glosa.isalpha():
        return "Alfabeto"
    return "Frases"


def _accion(mensaje: str) -> str:
    """Primera palabra del mensaje sin tildes: «Eliminó la seña…» -> «elimino»."""
    palabra = (mensaje.split() or ["evento"])[0].lower()
    palabra = "".join(c for c in unicodedata.normalize("NFD", palabra) if unicodedata.category(c) != "Mn")
    return palabra[:30]


class RepositorioPG(Repositorio):
    def __init__(self, dsn: str, raiz_datos: Path | None = None, raiz_modelos: Path | None = None) -> None:
        self.dsn = dsn
        with self._con() as con:  # falla aquí si no hay conexión o no existe el esquema
            if con.execute("SELECT to_regclass('public.usuario')").fetchone()[0] is None:
                raise RuntimeError("La base de datos no tiene las tablas. Ejecute scripts\\crear_bd.py.")
        super().__init__(raiz_datos, raiz_modelos)

    def _con(self):
        return bd.conectar(self.dsn)

    # --- persistencia (el JSON ya no se usa) ------------------------------
    def _cargar(self):
        from .repositorio import Sistema

        s = Sistema()
        s.usuarios = [u.__dict__ for u in self.usuarios()]  # para que __init__ no cree otro admin
        return s

    def _guardar(self) -> None:
        pass

    # --- usuarios -----------------------------------------------------------
    def usuarios(self, rol: str | None = None) -> list[Usuario]:
        with self._con() as con:
            filas = con.execute(
                """SELECT u.id_usuario, u.nombres, u.usuario, r.nombre, u.ci, u.correo_institucional,
                          coalesce(u.vigencia_certificado, ''), coalesce(u.respaldo_acreditacion, ''),
                          u.activo, u.hash_contrasena
                     FROM usuario u JOIN rol r ON r.id_rol = u.id_rol
                    WHERE %s::text IS NULL OR r.nombre = %s
                    ORDER BY u.id_usuario""", (rol, rol)).fetchall()
        res = []
        for f in filas:
            sal, hash_ = desempaquetar_hash(f[9])
            res.append(Usuario(id=f[0], nombres=f[1], usuario=f[2], rol=f[3], ci=f[4], correo=f[5],
                               vence=f[6].strip(), certificado=f[7], activo=f[8], sal=sal, hash=hash_))
        return res

    def crear_usuario(self, nombres: str, usuario: str, rol: str, contrasena: str = "", *,
                      sal: str = "", hash_: str = "", **extra) -> Usuario:
        """Crea un usuario. ``sal`` y ``hash_`` permiten importar uno existente sin conocer su clave."""
        if not sal:
            sal = os.urandom(16).hex()
            hash_ = _hash(contrasena, sal)
        with self._con() as con:
            if con.execute("SELECT 1 FROM usuario WHERE lower(usuario) = lower(%s)", (usuario,)).fetchone():
                raise ValueError(f"Ya existe el usuario «{usuario}».")
            id_ = con.execute(
                """INSERT INTO usuario (id_rol, nombres, usuario, correo_institucional, hash_contrasena,
                                        respaldo_acreditacion, activo, ci, vigencia_certificado)
                   VALUES ((SELECT id_rol FROM rol WHERE nombre = %s), %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id_usuario""",
                (rol, nombres, usuario, extra.get("correo", ""), empaquetar_hash(sal, hash_),
                 extra.get("certificado") or None, extra.get("activo", True), extra.get("ci", ""),
                 extra.get("vence") or None)).fetchone()[0]
        return next(u for u in self.usuarios() if u.id == id_)

    def actualizar_usuario(self, id_: int, **cambios) -> None:
        columnas = {"nombres": "nombres", "usuario": "usuario", "ci": "ci", "correo": "correo_institucional",
                    "vence": "vigencia_certificado", "certificado": "respaldo_acreditacion", "activo": "activo"}
        pares = [(columnas[k], v if v != "" or k not in ("vence", "certificado") else None)
                 for k, v in cambios.items() if k in columnas]
        if not pares:
            return
        from psycopg import sql

        consulta = sql.SQL("UPDATE usuario SET {} WHERE id_usuario = %s").format(
            sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c, _ in pares))
        with self._con() as con:
            con.execute(consulta, [v for _, v in pares] + [id_])

    def _id_usuario(self, con, usuario: str) -> int:
        fila = con.execute("SELECT id_usuario FROM usuario WHERE lower(usuario) = lower(%s)", (usuario,)).fetchone()
        if fila:
            return fila[0]
        fila = con.execute("""SELECT u.id_usuario FROM usuario u JOIN rol r ON r.id_rol = u.id_rol
                               WHERE r.nombre = 'administrador' ORDER BY u.id_usuario LIMIT 1""").fetchone()
        return fila[0]

    # --- señas -------------------------------------------------------------
    def _id_sena(self, con, glosa: str, tipo: str = "estatica", crear: bool = True) -> int | None:
        fila = con.execute("SELECT id_sena FROM sena WHERE glosa = %s", (glosa,)).fetchone()
        if fila or not crear:
            return fila[0] if fila else None
        con.execute("INSERT INTO categoria (nombre) VALUES (%s) ON CONFLICT (nombre) DO NOTHING", (_categoria(glosa),))
        return con.execute(
            """INSERT INTO sena (id_categoria, id_usuario_creador, glosa, tipo, estado)
               VALUES ((SELECT id_categoria FROM categoria WHERE nombre = %s), %s, %s, %s, 'activa')
               RETURNING id_sena""",
            (_categoria(glosa), self._id_usuario(con, "admin"), glosa, tipo)).fetchone()[0]

    def _meta_senas(self) -> dict[str, dict]:
        with self._con() as con:
            filas = con.execute("SELECT glosa, estado, version, coalesce(motivo_eliminacion, '') FROM sena").fetchall()
        return {g: {"estado": e, "version": v, "motivo": m} for g, e, v, m in filas}

    def senas(self) -> list[dict]:
        self.sincronizar_muestras()
        return super().senas()

    def sincronizar_muestras(self) -> None:
        """Registra en muestra_dataset cada archivo .npy de landmarks (seña, persona, partición)."""
        try:
            particion = ds.cargar_particion(self.landmarks)
        except (OSError, ValueError):
            particion = {}
        vistos: list[str] = []
        with self._con() as con:
            for tipo_bd, carpeta in (("estatica", "estaticas"), ("dinamica", "dinamicas")):
                base = self.landmarks / carpeta
                if not base.exists():
                    continue
                for d in sorted(x for x in base.iterdir() if x.is_dir()):
                    archivos = sorted(d.glob("*.npy"), key=lambda f: ds.orden_natural(f.stem))
                    if not archivos:
                        continue
                    id_sena = self._id_sena(con, d.name, tipo_bd)
                    for i, npy in enumerate(archivos):
                        ruta = npy.relative_to(self.datos).as_posix()
                        vistos.append(ruta)
                        n = len(np.load(npy, mmap_mode="r"))
                        con.execute(
                            """INSERT INTO muestra_dataset (id_sena, ruta_npy, particion, participante_anonimo,
                                                            n_muestras, fecha_captura)
                               VALUES (%s, %s, %s, %s, %s, %s)
                               ON CONFLICT (ruta_npy) DO UPDATE SET id_sena = EXCLUDED.id_sena,
                                   particion = EXCLUDED.particion, n_muestras = EXCLUDED.n_muestras""",
                            (id_sena, ruta, ds.particion_de(npy.stem, particion, i), npy.stem, n,
                             datetime.fromtimestamp(npy.stat().st_mtime)))
            con.execute("DELETE FROM muestra_dataset WHERE NOT (ruta_npy = ANY(%s))", (vistos,))

    def poner_estado(self, glosa: str, estado: str, usuario: str, motivo: str = "") -> None:
        with self._con() as con:
            id_sena = self._id_sena(con, glosa)
            con.execute("UPDATE sena SET estado = %s, motivo_eliminacion = coalesce(nullif(%s, ''), motivo_eliminacion) "
                        "WHERE id_sena = %s", (estado, motivo, id_sena))
        self.registrar(usuario, f"Cambió «{glosa}» a {estado}" + (f" · motivo: {motivo}" if motivo else ""))

    def archivar_sena(self, glosa: str, carpeta: str, usuario: str, motivo: str) -> None:
        self._mover_al_archivo(glosa, carpeta)
        with self._con() as con:
            id_sena = self._id_sena(con, glosa, "estatica" if carpeta == "estaticas" else "dinamica")
            con.execute("UPDATE sena SET estado = 'archivada', motivo_eliminacion = %s, fecha_archivado = now() "
                        "WHERE id_sena = %s", (motivo, id_sena))
            con.execute("DELETE FROM muestra_dataset WHERE id_sena = %s", (id_sena,))
        self.registrar(usuario, f"Eliminó la seña «{glosa}» · motivo: {motivo}")

    def renombrar_sena(self, glosa: str, nueva: str, carpeta: str, usuario: str) -> None:
        origen, destino = self.landmarks / carpeta / glosa, self.landmarks / carpeta / nueva
        if destino.exists():
            raise ValueError(f"Ya existe la seña «{nueva}».")
        with self._con() as con:
            if con.execute("SELECT 1 FROM sena WHERE glosa = %s", (nueva,)).fetchone():
                raise ValueError(f"Ya existe la seña «{nueva}».")
            if origen.exists():
                origen.rename(destino)
            con.execute("UPDATE sena SET glosa = %s WHERE glosa = %s", (nueva, glosa))
        self.sincronizar_muestras()
        self.registrar(usuario, f"Cambió la glosa «{glosa}» por «{nueva}»")

    def subir_version(self, glosa: str) -> int:
        with self._con() as con:
            id_sena = self._id_sena(con, glosa)
            return con.execute("UPDATE sena SET version = version + 1 WHERE id_sena = %s RETURNING version",
                               (id_sena,)).fetchone()[0]

    # --- bitácora ------------------------------------------------------------
    def registrar(self, usuario: str, mensaje: str) -> None:
        m = re.search(r"«([^»]+)»", mensaje)
        with self._con() as con:
            id_sena = self._id_sena(con, m.group(1), crear=False) if m else None
            con.execute("INSERT INTO bitacora_entrenamiento (id_usuario, id_sena, accion, detalle) "
                        "VALUES (%s, %s, %s, %s)", (self._id_usuario(con, usuario), id_sena, _accion(mensaje), mensaje))

    def bitacora(self, limite: int = 50) -> list[dict]:
        with self._con() as con:
            filas = con.execute(
                """SELECT b.fecha_hora, u.usuario, b.detalle FROM bitacora_entrenamiento b
                     JOIN usuario u ON u.id_usuario = b.id_usuario
                    ORDER BY b.fecha_hora DESC, b.id_evento DESC LIMIT %s""", (limite,)).fetchall()
        return [{"fecha": f.strftime("%d/%m %H:%M"), "usuario": u, "mensaje": (d or "").removeprefix("[importado] ")}
                for f, u, d in filas]

    # --- videos (Pipeline B) ------------------------------------------------
    def sincronizar_videos(self, entradas) -> None:
        """Registra en video_sena los videos/imágenes de la videoteca (ruta relativa a datos/)."""
        with self._con() as con:
            for e in entradas:
                tipo = "dinamica" if e.ruta.suffix.lower() in (".mp4", ".avi", ".mov", ".mkv", ".webm") else "estatica"
                id_sena = self._id_sena(con, e.glosa, tipo)
                try:
                    ruta = e.ruta.resolve().relative_to(self.datos.resolve()).as_posix()
                except ValueError:
                    ruta = str(e.ruta)
                con.execute("DELETE FROM video_sena WHERE id_sena = %s AND ruta_archivo <> %s", (id_sena, ruta))
                con.execute("INSERT INTO video_sena (id_sena, ruta_archivo) VALUES (%s, %s) "
                            "ON CONFLICT (id_sena, ruta_archivo) DO NOTHING", (id_sena, ruta))


def copiar_desde_json(origen: Repositorio, destino: RepositorioPG) -> dict:
    """Pasa usuarios, estados de señas y bitácora de sistema.json a PostgreSQL (sin duplicar)."""
    existentes = {u.usuario.lower() for u in destino.usuarios()}
    n_usuarios = 0
    for u in origen.usuarios():
        if u.usuario.lower() in existentes:
            continue
        destino.crear_usuario(u.nombres, u.usuario, u.rol, sal=u.sal, hash_=u.hash, ci=u.ci, correo=u.correo,
                              vence=u.vence, certificado=u.certificado, activo=u.activo)
        n_usuarios += 1
    # el admin creado por defecto en PostgreSQL toma la contraseña que tenía en el JSON
    for u in origen.usuarios():
        with destino._con() as con:
            con.execute("UPDATE usuario SET hash_contrasena = %s WHERE lower(usuario) = lower(%s)",
                        (empaquetar_hash(u.sal, u.hash), u.usuario))
    n_senas = 0
    for glosa, meta in origen._s.senas.items():
        with destino._con() as con:
            id_sena = destino._id_sena(con, glosa)
            con.execute("UPDATE sena SET estado = %s, version = %s, motivo_eliminacion = nullif(%s, '') "
                        "WHERE id_sena = %s", (meta.get("estado", "activa"), meta.get("version", 1),
                                               meta.get("motivo", ""), id_sena))
        n_senas += 1
    n_bitacora = 0
    with destino._con() as con:
        ya = con.execute("SELECT count(*) FROM bitacora_entrenamiento WHERE detalle LIKE '[importado]%%'").fetchone()[0]
    if not ya:
        anio = datetime.now().year
        for b in reversed(origen.bitacora(limite=10_000)):
            try:
                fecha = datetime.strptime(f"{b['fecha']} {anio}", "%d/%m %H:%M %Y")
            except ValueError:
                fecha = datetime.now()
            with destino._con() as con:
                con.execute("INSERT INTO bitacora_entrenamiento (id_usuario, accion, detalle, fecha_hora) "
                            "VALUES (%s, %s, %s, %s)", (destino._id_usuario(con, b["usuario"]), _accion(b["mensaje"]),
                                                        "[importado] " + b["mensaje"], fecha))
            n_bitacora += 1
    destino.sincronizar_muestras()
    return {"usuarios": n_usuarios, "senas": n_senas, "bitacora": n_bitacora}


__all__ = ["RepositorioPG", "copiar_desde_json", "empaquetar_hash", "desempaquetar_hash"]
