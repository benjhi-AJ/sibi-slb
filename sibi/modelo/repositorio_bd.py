"""Operaciones de escritura y lectura de la gestión en PostgreSQL (tablas de db/esquema.sql).

Cada operación es una función ``op_<nombre>(con, **datos)``. El Repositorio las llama
cuando hay conexión; si no la hay, guarda ``{"op": nombre, "datos": {...}}`` como
pendiente y la aplica al volver la conexión (``aplicar``). Por eso los datos de cada
operación son solo valores simples (texto, números), que se pueden guardar en JSON.
"""
from __future__ import annotations

import re
from datetime import datetime

ITERACIONES_PBKDF2 = 200_000


def hash_bd(sal: str, hash_: str) -> str:
    return f"pbkdf2_sha256${ITERACIONES_PBKDF2}${sal}${hash_}"


def hash_local(valor: str) -> tuple[str, str] | None:
    """(sal, hash) desde el formato de la base, o None si no es PBKDF2 con las mismas iteraciones."""
    partes = valor.split("$")
    if len(partes) == 4 and partes[0] == "pbkdf2_sha256" and partes[1] == str(ITERACIONES_PBKDF2):
        return partes[2], partes[3]
    return None


def categoria_de(glosa: str) -> str:
    if glosa.isdigit():
        return "Números"
    if len(glosa) <= 2 or glosa in ("CH", "LL", "RR"):
        return "Alfabeto"
    return "Frases"


def accion_de(mensaje: str) -> str:
    m = mensaje.lower()
    for clave, accion in (("sesión", "sesion"), ("inició el entrenamiento", "capturar"), ("eliminó", "eliminar"),
                          ("descart", "eliminar"), ("restauró", "restaurar"), ("activó el modelo", "aprobar"),
                          ("conservó", "aprobar"), ("inactiva", "desactivar"), ("desactivó", "desactivar"),
                          ("registró", "crear"), ("editó", "crear"), ("error", "error")):
        if clave in m:
            return accion
    return "otro"


def _id_usuario(con, usuario: str | None) -> int | None:
    if not usuario:
        return None
    fila = con.execute("SELECT id_usuario FROM usuario WHERE lower(usuario) = lower(%s)", (usuario,)).fetchone()
    return fila[0] if fila else None


def _id_admin(con) -> int:
    return con.execute("""SELECT u.id_usuario FROM usuario u JOIN rol r USING (id_rol)
                          WHERE r.nombre = 'administrador' ORDER BY u.id_usuario LIMIT 1""").fetchone()[0]


def _asegurar_sena(con, glosa: str, tipo: str, usuario: str | None = None, estado: str = "capturando") -> int:
    """id de la seña; si no existe se crea (tipo: 'estaticas'/'dinamicas' o 'estatica'/'dinamica')."""
    fila = con.execute("SELECT id_sena FROM sena WHERE glosa = %s", (glosa,)).fetchone()
    if fila:
        return fila[0]
    tipo_bd = "dinamica" if tipo.startswith("dinamica") else "estatica"
    creador = _id_usuario(con, usuario) or _id_admin(con)
    return con.execute(
        """INSERT INTO sena (id_categoria, id_usuario_creador, glosa, tipo, estado)
           VALUES ((SELECT id_categoria FROM categoria WHERE nombre = %s), %s, %s, %s, %s) RETURNING id_sena""",
        (categoria_de(glosa), creador, glosa, tipo_bd, estado)).fetchone()[0]


# ---------------------------------------------------------------- operaciones
def op_usuario(con, usuario: str, nombres: str, rol: str, ci: str = "", correo: str = "", vence: str = "",
               certificado: str = "", activo: bool = True, sal: str = "", hash: str = "", **_otros) -> int:
    """Crea o actualiza un usuario (clave: el nombre de usuario). Devuelve su id en la base."""
    return con.execute(
        """INSERT INTO usuario (id_rol, nombres, usuario, ci, correo_institucional, hash_contrasena,
                                respaldo_acreditacion, certificado_vence, activo)
           VALUES ((SELECT id_rol FROM rol WHERE nombre = %s), %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (usuario) DO UPDATE SET
             id_rol = EXCLUDED.id_rol, nombres = EXCLUDED.nombres, ci = EXCLUDED.ci,
             correo_institucional = EXCLUDED.correo_institucional, hash_contrasena = EXCLUDED.hash_contrasena,
             respaldo_acreditacion = EXCLUDED.respaldo_acreditacion, certificado_vence = EXCLUDED.certificado_vence,
             activo = EXCLUDED.activo
           RETURNING id_usuario""",
        (rol, nombres, usuario, ci, correo, hash_bd(sal, hash), certificado or None, vence or None, activo)).fetchone()[0]


def op_bitacora(con, usuario: str, mensaje: str, fecha_hora: str) -> None:
    glosa = re.search(r"«([^»]+)»", mensaje)
    id_sena = None
    if glosa:
        fila = con.execute("SELECT id_sena FROM sena WHERE glosa = %s", (glosa.group(1),)).fetchone()
        id_sena = fila[0] if fila else None
    con.execute("""INSERT INTO bitacora_entrenamiento (id_usuario, id_sena, accion, detalle, fecha_hora)
                   VALUES (%s, %s, %s, %s, %s)""",
                (_id_usuario(con, usuario), id_sena, accion_de(mensaje), mensaje, fecha_hora))


def op_estado_sena(con, glosa: str, tipo: str, estado: str, motivo: str = "", usuario: str = "") -> None:
    id_sena = _asegurar_sena(con, glosa, tipo, usuario, estado)
    con.execute("""UPDATE sena SET estado = %s,
                     motivo_eliminacion = COALESCE(NULLIF(%s::text, ''), motivo_eliminacion),
                     fecha_archivado = CASE WHEN %s::text = 'archivada' THEN now() ELSE fecha_archivado END
                   WHERE id_sena = %s""", (estado, motivo, estado, id_sena))


def op_version_sena(con, glosa: str, tipo: str, version: int) -> None:
    id_sena = _asegurar_sena(con, glosa, tipo)
    con.execute("UPDATE sena SET version = %s WHERE id_sena = %s", (version, id_sena))


def op_renombrar_sena(con, glosa: str, nueva: str, carpeta: str) -> None:
    con.execute("UPDATE sena SET glosa = %s WHERE glosa = %s", (nueva, glosa))
    con.execute("""UPDATE muestra_dataset SET ruta_npy = %s::text || substr(ruta_npy, %s)
                   WHERE ruta_npy LIKE %s""",
                (f"{carpeta}/{nueva}/", len(f"{carpeta}/{glosa}/") + 1, f"{carpeta}/{glosa}/%"))


def op_muestra(con, id_muestra: int | str = "", fecha_captura: str = "", origen: str = "app", usuario: str = "",
               tipo: str = "estaticas", glosa: str = "", participante: str = "", ruta_npy: str = "",
               fila_inicio: int | str = 0, fila_fin: int | str = 0, particion: str = "entrenamiento",
               **_otros) -> None:
    id_sena = _asegurar_sena(con, glosa, tipo, usuario)
    con.execute(
        """INSERT INTO muestra_dataset (id_sena, id_usuario, origen, ruta_npy, fila_inicio, fila_fin, particion,
                                        participante_anonimo, fecha_captura)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (ruta_npy, fila_inicio) DO UPDATE SET fila_fin = EXCLUDED.fila_fin,
             particion = EXCLUDED.particion""",
        (id_sena, _id_usuario(con, usuario), origen, ruta_npy, int(fila_inicio), int(fila_fin), particion,
         participante, fecha_captura or datetime.now()))


def op_version_modelo(con, tipo_modelo: str, numero: int, ruta_keras: str, exactitud_global: float,
                      exactitud_clases_previas: float | None, por_clase: list, usuario: str = "",
                      activa: bool = True, observacion: str | None = None) -> None:
    """Registra una versión de modelo (MLP/GRU) con sus métricas por seña; si queda activa, las demás no."""
    aprobador = _id_usuario(con, usuario) or _id_admin(con)
    if activa:
        con.execute("UPDATE version_modelo SET activa = false WHERE tipo_modelo = %s", (tipo_modelo,))
    id_version = con.execute(
        """INSERT INTO version_modelo (id_usuario_aprobador, tipo_modelo, numero, ruta_keras, exactitud_global,
                                       exactitud_clases_previas, activa, observacion)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (tipo_modelo, numero) DO UPDATE SET ruta_keras = EXCLUDED.ruta_keras,
             exactitud_global = EXCLUDED.exactitud_global,
             exactitud_clases_previas = EXCLUDED.exactitud_clases_previas, activa = EXCLUDED.activa,
             observacion = EXCLUDED.observacion
           RETURNING id_version""",
        (aprobador, tipo_modelo, numero, ruta_keras, exactitud_global, exactitud_clases_previas, activa,
         observacion)).fetchone()[0]
    for m in por_clase:
        fila = con.execute("SELECT id_sena FROM sena WHERE glosa = %s", (m["sena"],)).fetchone()
        if fila:
            con.execute(
                """INSERT INTO metrica_clase (id_version, id_sena, precision, exhaustividad, f1, soporte)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (id_version, id_sena) DO UPDATE SET precision = EXCLUDED.precision,
                     exhaustividad = EXCLUDED.exhaustividad, f1 = EXCLUDED.f1, soporte = EXCLUDED.soporte""",
                (id_version, fila[0], m["precision"], m["exhaustividad"], m["f1"], m.get("soporte")))


def op_version_activa(con, tipo_modelo: str, numero: int) -> None:
    """Después de restaurar la versión anterior: solo esa versión queda activa."""
    con.execute("UPDATE version_modelo SET activa = (numero = %s) WHERE tipo_modelo = %s", (numero, tipo_modelo))


OPERACIONES = {nombre[3:]: f for nombre, f in globals().items() if nombre.startswith("op_")}


def aplicar(con, op: str, datos: dict):
    return OPERACIONES[op](con, **datos)


# ---------------------------------------------------------------- lectura
def leer_estado(con) -> dict:
    """Usuarios, estado de las señas y bitácora reciente, en el formato de datos/sistema.json."""
    usuarios = []
    for (id_, nombres, usuario, rol, ci, correo, cert, vence, activo, hash_) in con.execute(
            """SELECT u.id_usuario, u.nombres, u.usuario, r.nombre, u.ci, u.correo_institucional,
                      u.respaldo_acreditacion, u.certificado_vence, u.activo, u.hash_contrasena
               FROM usuario u JOIN rol r USING (id_rol) ORDER BY u.id_usuario"""):
        sal_hash = hash_local(hash_)
        if sal_hash is None:  # formato de contraseña desconocido: no se puede validar desde la app
            continue
        usuarios.append({"id": id_, "nombres": nombres, "usuario": usuario, "rol": rol, "ci": ci or "",
                         "correo": correo or "", "vence": (vence or "").strip(), "certificado": cert or "",
                         "activo": activo, "sal": sal_hash[0], "hash": sal_hash[1]})
    senas = {glosa: {"estado": estado, "version": version, **({"motivo": motivo} if motivo else {})}
             for glosa, estado, version, motivo in con.execute(
                 "SELECT glosa, estado, version, motivo_eliminacion FROM sena")}
    bitacora = [{"fecha": f.strftime("%d/%m %H:%M"), "usuario": u or "?", "mensaje": d or a}
                for f, u, d, a in con.execute(
                    """SELECT b.fecha_hora, u.usuario, b.detalle, b.accion FROM bitacora_entrenamiento b
                       LEFT JOIN usuario u USING (id_usuario) ORDER BY b.fecha_hora DESC, b.id_evento DESC
                       LIMIT 200""")]
    return {"usuarios": usuarios, "senas": senas, "bitacora": bitacora}
