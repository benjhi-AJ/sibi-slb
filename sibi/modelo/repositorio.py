"""Datos de gestión: usuarios (entrenadores), estado de las señas, versiones y bitácora.

Hay dos formas de guardarlos, con la misma interfaz:

* ``RepositorioBD``: PostgreSQL (tablas ``usuario``, ``rol``, ``sena`` y
  ``bitacora_entrenamiento`` de db/esquema.sql). Es la forma normal.
* ``Repositorio``: el archivo ``datos/sistema.json``. Se usa cuando PostgreSQL
  no está instalado o no responde, para que el programa siga funcionando (RNF-04).

``abrir_repositorio`` elige una u otra al arrancar.

Primer uso: se crea el usuario ``admin`` con contraseña ``admin123`` (cámbiela).
A cada entrenador nuevo se le asigna como contraseña inicial su número de CI.
Tras 5 intentos fallidos la cuenta se bloquea 15 minutos; al reactivarla el
administrador también la desbloquea.

Los modelos entrenados (versiones activa y anterior) siguen en la carpeta
``modelos/``; la bitácora registra cada activación y restauración.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from sibi.modelo import contrasenas

RAIZ_REPO = Path(__file__).resolve().parents[2]
ESTADOS_SENA = ("activa", "inactiva", "en_revision", "rechazada", "archivada")
MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 15
# Valores de bitacora_entrenamiento.accion (varchar(20))
ACCIONES = ("iniciar_sesion", "bloquear", "crear", "editar", "desactivar", "reactivar", "capturar", "entrenar",
            "aprobar", "conservar", "rechazar", "eliminar", "modificar", "restaurar", "cambiar_estado", "error", "otro")


def _hash(contrasena: str, sal: str) -> str:
    return contrasenas.pbkdf2(contrasena, sal)


@dataclass
class Usuario:
    id: int
    nombres: str
    usuario: str
    rol: str  # "administrador" o "docente"
    ci: str = ""
    correo: str = ""
    vence: str = ""  # vigencia del certificado LSB, "AAAA-MM"
    certificado: str = ""  # ruta del documento adjunto
    activo: bool = True
    sal: str = ""
    hash: str = ""
    intentos_fallidos: int = 0
    bloqueado_hasta: str = ""  # ISO "AAAA-MM-DDTHH:MM:SS"; vacío = sin bloqueo

    @property
    def certificacion(self) -> str:
        if not self.vence:
            return "Sin certificado"
        vencido = self.vence < datetime.now().strftime("%Y-%m")
        mes = f"{self.vence[5:7]}/{self.vence[:4]}"
        return f"Vencida ({mes})" if vencido else f"Vigente hasta {mes}"

    @property
    def bloqueado(self) -> bool:
        return bool(self.bloqueado_hasta) and self.bloqueado_hasta > datetime.now().isoformat(timespec="seconds")


CAMPOS_EDITABLES = {"nombres", "usuario", "rol", "ci", "correo", "vence", "certificado", "activo"}


@dataclass
class Sistema:
    usuarios: list[dict] = field(default_factory=list)
    senas: dict[str, dict] = field(default_factory=dict)  # glosa -> {estado, motivo, version}
    bitacora: list[dict] = field(default_factory=list)


def _usuario_desde_dict(d: dict) -> Usuario:
    validos = {f.name for f in fields(Usuario)}
    return Usuario(**{k: v for k, v in d.items() if k in validos})


class Repositorio:
    """Versión sin servidor: guarda todo en ``datos/sistema.json``."""

    en_bd = False

    def __init__(self, raiz_datos: Path | None = None, raiz_modelos: Path | None = None) -> None:
        self._rutas(raiz_datos, raiz_modelos)
        self.archivo = self.datos / "sistema.json"
        self._s = self._cargar()
        if not self.usuarios("administrador"):
            self.crear_usuario("Administrador", "admin", "administrador", contrasena="admin123")

    def _rutas(self, raiz_datos, raiz_modelos) -> None:
        self.datos = Path(raiz_datos or RAIZ_REPO / "datos")
        self.modelos = Path(raiz_modelos or RAIZ_REPO / "modelos")
        self.landmarks = self.datos / "landmarks"

    # --- persistencia ---------------------------------------------------
    def _cargar(self) -> Sistema:
        if self.archivo.exists():
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            return Sistema(d.get("usuarios", []), d.get("senas", {}), d.get("bitacora", []))
        return Sistema()

    def _guardar(self) -> None:
        self.datos.mkdir(parents=True, exist_ok=True)
        tmp = self.archivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self._s), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.archivo)

    # --- usuarios -------------------------------------------------------
    def usuarios(self, rol: str | None = None) -> list[Usuario]:
        lista = [_usuario_desde_dict(u) for u in self._s.usuarios]
        return [u for u in lista if rol is None or u.rol == rol]

    def crear_usuario(self, nombres: str, usuario: str, rol: str, contrasena: str, **extra) -> Usuario:
        if any(u["usuario"].lower() == usuario.lower() for u in self._s.usuarios):
            raise ValueError(f"Ya existe el usuario «{usuario}».")
        sal = os.urandom(16).hex()
        nuevo = Usuario(id=max([u["id"] for u in self._s.usuarios] + [0]) + 1, nombres=nombres, usuario=usuario,
                        rol=rol, sal=sal, hash=_hash(contrasena, sal), **extra)
        self._s.usuarios.append(asdict(nuevo))
        self._guardar()
        return nuevo

    def actualizar_usuario(self, id_: int, **cambios) -> None:
        cambios = {k: v for k, v in cambios.items() if k in CAMPOS_EDITABLES}
        if cambios.get("activo") is True:  # reactivar también desbloquea (fig. 3.17)
            cambios.update(intentos_fallidos=0, bloqueado_hasta="")
        for u in self._s.usuarios:
            if u["id"] == id_:
                u.update(cambios)
        self._guardar()

    def _buscar_login(self, login: str) -> Usuario | None:
        login = login.strip().lower()
        return next((u for u in self.usuarios() if login and login in (u.usuario.lower(), u.correo.lower())), None)

    def _contrasena_valida(self, u: Usuario, contrasena: str) -> bool:
        return u.hash == _hash(contrasena, u.sal)

    def _guardar_intentos(self, u: Usuario, intentos: int, bloqueado_hasta: str) -> None:
        for d in self._s.usuarios:
            if d["id"] == u.id:
                d.update(intentos_fallidos=intentos, bloqueado_hasta=bloqueado_hasta)
        self._guardar()

    def autenticar(self, usuario: str, contrasena: str, rol: str) -> Usuario:
        """Devuelve el usuario o lanza ValueError con un mensaje para mostrar (fig. 3.16)."""
        u = self._buscar_login(usuario)
        if u is None:
            raise ValueError("Usuario o contraseña incorrectos.")
        if u.bloqueado:
            minutos = max(1, int((datetime.fromisoformat(u.bloqueado_hasta) - datetime.now()).total_seconds() // 60) + 1)
            raise ValueError(f"Cuenta bloqueada por {MAX_INTENTOS} intentos fallidos. Intente en {minutos} min "
                             "o pida al administrador que la reactive.")
        if not self._contrasena_valida(u, contrasena):
            intentos = u.intentos_fallidos + 1
            if intentos >= MAX_INTENTOS:
                hasta = (datetime.now() + timedelta(minutes=MINUTOS_BLOQUEO)).isoformat(timespec="seconds")
                self._guardar_intentos(u, 0, hasta)
                self.registrar(u.usuario, f"Cuenta bloqueada {MINUTOS_BLOQUEO} min tras {MAX_INTENTOS} intentos fallidos",
                               accion="bloquear")
                raise ValueError(f"Contraseña incorrecta {MAX_INTENTOS} veces. La cuenta quedó bloqueada "
                                 f"{MINUTOS_BLOQUEO} minutos.")
            self._guardar_intentos(u, intentos, "")
            raise ValueError("Usuario o contraseña incorrectos.")
        if not u.activo:
            raise ValueError("Esta cuenta está desactivada. Pida ayuda al administrador.")
        if rol == "administrador" and u.rol != "administrador":
            raise ValueError("Esta cuenta no tiene rol de administrador.")
        if u.intentos_fallidos or u.bloqueado_hasta:
            self._guardar_intentos(u, 0, "")
            u.intentos_fallidos, u.bloqueado_hasta = 0, ""
        return u

    # --- señas ----------------------------------------------------------
    def _meta_senas(self) -> dict[str, dict]:
        return self._s.senas

    def senas(self) -> list[dict]:
        """Señas con datos capturados: glosa, tipo, muestras, personas, versión y estado."""
        metas = self._meta_senas()
        filas: dict[str, dict] = {}
        for tipo, carpeta in (("Estática", "estaticas"), ("Con movimiento", "dinamicas")):
            for d in sorted((self.landmarks / carpeta).glob("*")) if (self.landmarks / carpeta).exists() else []:
                if not d.is_dir():
                    continue
                n, personas = 0, 0
                for npy in d.glob("*.npy"):
                    m = len(np.load(npy, mmap_mode="r"))
                    n += m
                    personas += m > 0
                meta = metas.get(d.name, {})
                filas[d.name] = {"glosa": d.name, "tipo": tipo, "carpeta": carpeta, "muestras": n,
                                 "personas": personas, "version": meta.get("version", 1),
                                 "estado": meta.get("estado", "activa")}
        return sorted(filas.values(), key=lambda f: (f["tipo"] != "Estática", f["glosa"]))

    def inactivas(self) -> set[str]:
        return {g for g, m in self._meta_senas().items() if m.get("estado") not in (None, "activa")}

    def _carpeta_de(self, glosa: str) -> str:
        return "dinamicas" if (self.landmarks / "dinamicas" / glosa).is_dir() else "estaticas"

    def _poner_meta(self, glosa: str, usuario: str, carpeta: str | None = None, **valores) -> None:
        self._s.senas.setdefault(glosa, {}).update(valores)
        self._guardar()

    def poner_estado(self, glosa: str, estado: str, usuario: str, motivo: str = "") -> None:
        valores = {"estado": estado, **({"motivo": motivo} if motivo else {})}
        self._poner_meta(glosa, usuario, **valores)
        accion = {"rechazada": "rechazar", "inactiva": "desactivar"}.get(estado, "cambiar_estado")
        self.registrar(usuario, f"Cambió «{glosa}» a {estado}" + (f" · motivo: {motivo}" if motivo else ""),
                       accion=accion, glosa=glosa)

    def archivar_sena(self, glosa: str, carpeta: str, usuario: str, motivo: str) -> None:
        """Elimina la seña del entrenamiento moviendo sus muestras a datos/archivo (30 días)."""
        origen = self.landmarks / carpeta / glosa
        destino = self.datos / "archivo" / datetime.now().strftime("%Y%m%d-%H%M%S") / carpeta / glosa
        if origen.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origen), str(destino))
        self._poner_meta(glosa, usuario, carpeta, estado="archivada", motivo=motivo)
        self.registrar(usuario, f"Eliminó la seña «{glosa}» · motivo: {motivo}", accion="eliminar", glosa=glosa)

    def _renombrar_meta(self, glosa: str, nueva: str) -> None:
        self._s.senas[nueva] = self._s.senas.pop(glosa, {})
        self._guardar()

    def renombrar_sena(self, glosa: str, nueva: str, carpeta: str, usuario: str) -> None:
        origen, destino = self.landmarks / carpeta / glosa, self.landmarks / carpeta / nueva
        if destino.exists():
            raise ValueError(f"Ya existe la seña «{nueva}».")
        self._renombrar_meta(glosa, nueva)
        if origen.exists():
            origen.rename(destino)
        self.registrar(usuario, f"Cambió la glosa «{glosa}» por «{nueva}»", accion="modificar", glosa=nueva)

    def subir_version(self, glosa: str) -> int:
        version = self._meta_senas().get(glosa, {}).get("version", 1) + 1
        self._poner_meta(glosa, "", version=version)
        return version

    # --- modelos --------------------------------------------------------
    def versiones(self) -> dict[str, dict]:
        res = {}
        for nombre in ("mlp", "gru"):
            meta = self.modelos / f"{nombre}.json"
            info = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
            anterior = self.modelos / f"{nombre}_anterior.json"
            info_ant = json.loads(anterior.read_text(encoding="utf-8")) if anterior.exists() else None
            res[nombre] = {
                "existe": (self.modelos / f"{nombre}.keras").exists(),
                "version": info.get("version", 1),
                "exactitud": info.get("metricas", {}).get("exactitud_prueba"),
                "anterior": info_ant.get("version", 1) if info_ant else None,
            }
        return res

    def restaurar_anterior(self, nombre: str, usuario: str) -> None:
        """Intercambia la versión activa con la anterior (RF-21)."""
        for ext in (".keras", ".json"):
            act, ant = self.modelos / f"{nombre}{ext}", self.modelos / f"{nombre}_anterior{ext}"
            tmp = self.modelos / f"{nombre}_tmp{ext}"
            if ant.exists():
                if act.exists():
                    act.rename(tmp)
                ant.rename(act)
                if tmp.exists():
                    tmp.rename(ant)
        self.registrar(usuario, f"Restauró la versión anterior del modelo {nombre.upper()}", accion="restaurar")

    # --- bitácora -------------------------------------------------------
    def registrar(self, usuario: str, mensaje: str, accion: str = "otro", glosa: str | None = None) -> None:
        self._s.bitacora.insert(0, {"fecha": datetime.now().strftime("%d/%m %H:%M"), "usuario": usuario,
                                    "mensaje": mensaje, "accion": accion, "glosa": glosa})
        del self._s.bitacora[200:]
        self._guardar()

    def bitacora(self, limite: int = 50) -> list[dict]:
        return self._s.bitacora[:limite]


def _categoria(glosa: str) -> str:
    if glosa.isdigit():
        return "Números"
    if len(glosa) == 1 or glosa in ("CH", "LL", "RR"):
        return "Alfabeto"
    return "Frases"


class RepositorioBD(Repositorio):
    """Versión PostgreSQL: usuarios, estado de las señas y bitácora en la base de datos."""

    en_bd = True

    def __init__(self, dsn: str, raiz_datos: Path | None = None, raiz_modelos: Path | None = None) -> None:
        self._rutas(raiz_datos, raiz_modelos)
        self.dsn = dsn
        with self._con() as con:
            if con.execute("SELECT to_regclass('public.usuario')").fetchone()[0] is None:
                raise RuntimeError("La base de datos no tiene las tablas de SIBI-SLB (ejecute scripts\\crear_bd.py).")
        if not self.usuarios("administrador"):
            self.crear_usuario("Administrador", "admin", "administrador", contrasena="admin123")

    def _con(self):
        from sibi.modelo import bd

        return bd.conectar(self.dsn)

    # --- usuarios -------------------------------------------------------
    _SELECT_USUARIO = """
        SELECT u.id_usuario, u.nombres, u.usuario, r.nombre, coalesce(u.ci, ''), u.correo_institucional,
               coalesce(to_char(u.vigencia_acreditacion, 'YYYY-MM'), ''), coalesce(u.respaldo_acreditacion, ''),
               u.activo, u.hash_contrasena, u.intentos_fallidos, u.bloqueado_hasta
          FROM usuario u JOIN rol r ON r.id_rol = u.id_rol"""

    @staticmethod
    def _fila_a_usuario(f) -> Usuario:
        return Usuario(id=f[0], nombres=f[1], usuario=f[2], rol=f[3], ci=f[4], correo=f[5], vence=f[6],
                       certificado=f[7], activo=f[8], hash=f[9].strip(), intentos_fallidos=f[10],
                       bloqueado_hasta=f[11].isoformat(timespec="seconds") if f[11] else "")

    def usuarios(self, rol: str | None = None) -> list[Usuario]:
        with self._con() as con:
            filas = con.execute(self._SELECT_USUARIO + " WHERE %(rol)s::text IS NULL OR r.nombre = %(rol)s"
                                " ORDER BY u.id_usuario", {"rol": rol}).fetchall()
        return [self._fila_a_usuario(f) for f in filas]

    @staticmethod
    def _vigencia(vence: str):
        if not vence:
            return None
        try:
            return datetime.strptime(vence, "%Y-%m").date()
        except ValueError:
            raise ValueError(f"La vigencia «{vence[5:]}/{vence[:4]}» no es un mes válido (MM/AAAA).") from None

    def crear_usuario(self, nombres: str, usuario: str, rol: str, contrasena: str | None = None,
                      hash_contrasena: str | None = None, **extra) -> Usuario:
        import psycopg

        hash_ = hash_contrasena or contrasenas.generar(contrasena)
        try:
            with self._con() as con:
                id_ = con.execute(
                    """INSERT INTO usuario (id_rol, nombres, usuario, correo_institucional, hash_contrasena, ci,
                                            vigencia_acreditacion, respaldo_acreditacion, activo)
                       VALUES ((SELECT id_rol FROM rol WHERE nombre = %s), %s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING id_usuario""",
                    (rol, nombres, usuario, extra.get("correo", ""), hash_, extra.get("ci") or None,
                     self._vigencia(extra.get("vence", "")), extra.get("certificado") or None,
                     extra.get("activo", True))).fetchone()[0]
        except psycopg.errors.UniqueViolation:
            raise ValueError(f"Ya existe el usuario «{usuario}».") from None
        return next(u for u in self.usuarios() if u.id == id_)

    def actualizar_usuario(self, id_: int, **cambios) -> None:
        columnas = {"nombres": "nombres", "usuario": "usuario", "ci": "ci", "correo": "correo_institucional",
                    "vence": "vigencia_acreditacion", "certificado": "respaldo_acreditacion", "activo": "activo"}
        sets, valores = [], []
        for k, v in cambios.items():
            if k == "rol":
                sets.append("id_rol = (SELECT id_rol FROM rol WHERE nombre = %s)")
            elif k in columnas:
                sets.append(f"{columnas[k]} = %s")
                v = self._vigencia(v) if k == "vence" else (v or None) if k in ("ci", "certificado") else v
            else:
                continue
            valores.append(v)
        if cambios.get("activo") is True:  # reactivar también desbloquea (fig. 3.17)
            sets += ["intentos_fallidos = 0", "bloqueado_hasta = NULL"]
        if sets:
            with self._con() as con:
                con.execute(f"UPDATE usuario SET {', '.join(sets)} WHERE id_usuario = %s", (*valores, id_))

    def _buscar_login(self, login: str) -> Usuario | None:
        with self._con() as con:
            f = con.execute(self._SELECT_USUARIO + " WHERE lower(u.usuario) = lower(%(l)s)"
                            " OR (u.correo_institucional <> '' AND lower(u.correo_institucional) = lower(%(l)s))"
                            " ORDER BY lower(u.usuario) = lower(%(l)s) DESC LIMIT 1", {"l": login.strip()}).fetchone()
        return self._fila_a_usuario(f) if f else None

    def _contrasena_valida(self, u: Usuario, contrasena: str) -> bool:
        if not contrasenas.verificar(contrasena, u.hash):
            return False
        if contrasenas.necesita_actualizar(u.hash):  # usuario importado de sistema.json: pasar a bcrypt
            with self._con() as con:
                con.execute("UPDATE usuario SET hash_contrasena = %s WHERE id_usuario = %s",
                            (contrasenas.generar(contrasena), u.id))
        return True

    def _guardar_intentos(self, u: Usuario, intentos: int, bloqueado_hasta: str) -> None:
        with self._con() as con:
            con.execute("UPDATE usuario SET intentos_fallidos = %s, bloqueado_hasta = %s WHERE id_usuario = %s",
                        (intentos, bloqueado_hasta or None, u.id))

    # --- señas ----------------------------------------------------------
    def _meta_senas(self) -> dict[str, dict]:
        with self._con() as con:
            filas = con.execute("SELECT glosa, estado, coalesce(motivo_eliminacion, ''), version FROM sena").fetchall()
        return {g: {"estado": e, "motivo": m, "version": v} for g, e, m, v in filas}

    def _id_usuario(self, con, usuario: str) -> int | None:
        f = con.execute("SELECT id_usuario FROM usuario WHERE lower(usuario) = lower(%s)", (usuario,)).fetchone()
        return f[0] if f else None

    def _id_sena(self, con, glosa: str, usuario: str, carpeta: str | None = None) -> int:
        """id de la seña; si aún no está en la tabla la registra (estado activa, como en las carpetas)."""
        f = con.execute("SELECT id_sena FROM sena WHERE glosa = %s", (glosa,)).fetchone()
        if f:
            return f[0]
        creador = self._id_usuario(con, usuario) or con.execute(
            "SELECT min(u.id_usuario) FROM usuario u JOIN rol r USING (id_rol) WHERE r.nombre = 'administrador'"
        ).fetchone()[0]
        carpeta = carpeta or self._carpeta_de(glosa)
        return con.execute(
            """INSERT INTO sena (id_categoria, id_usuario_creador, glosa, tipo, estado)
               VALUES ((SELECT id_categoria FROM categoria WHERE nombre = %s), %s, %s, %s, 'activa')
               ON CONFLICT (glosa) DO UPDATE SET glosa = EXCLUDED.glosa
               RETURNING id_sena""",
            (_categoria(glosa), creador, glosa, "dinamica" if carpeta == "dinamicas" else "estatica")).fetchone()[0]

    def _poner_meta(self, glosa: str, usuario: str, carpeta: str | None = None, **valores) -> None:
        columnas = {"estado": "estado", "motivo": "motivo_eliminacion", "version": "version"}
        sets = [f"{columnas[k]} = %s" for k in valores]
        if valores.get("estado") == "archivada":
            sets.append("fecha_archivado = now()")
        with self._con() as con:
            id_ = self._id_sena(con, glosa, usuario, carpeta)
            con.execute(f"UPDATE sena SET {', '.join(sets)} WHERE id_sena = %s", (*valores.values(), id_))

    def _renombrar_meta(self, glosa: str, nueva: str) -> None:
        import psycopg

        try:
            with self._con() as con:
                con.execute("UPDATE sena SET glosa = %s WHERE glosa = %s", (nueva, glosa))
        except psycopg.errors.UniqueViolation:
            raise ValueError(f"Ya existe la seña «{nueva}».") from None

    # --- bitácora -------------------------------------------------------
    def registrar(self, usuario: str, mensaje: str, accion: str = "otro", glosa: str | None = None) -> None:
        with self._con() as con:
            id_usuario = self._id_usuario(con, usuario)
            if id_usuario is None:  # bitacora_entrenamiento.id_usuario es obligatorio
                return
            id_sena = self._id_sena(con, glosa, usuario) if glosa else None
            con.execute("""INSERT INTO bitacora_entrenamiento (id_usuario, id_sena, accion, detalle)
                           VALUES (%s, %s, %s, %s)""", (id_usuario, id_sena, accion[:20], mensaje))

    def bitacora(self, limite: int = 50) -> list[dict]:
        with self._con() as con:
            filas = con.execute(
                """SELECT to_char(b.fecha_hora, 'DD/MM HH24:MI'), u.usuario, coalesce(b.detalle, b.accion),
                          b.accion, s.glosa
                     FROM bitacora_entrenamiento b
                     JOIN usuario u ON u.id_usuario = b.id_usuario
                     LEFT JOIN sena s ON s.id_sena = b.id_sena
                    ORDER BY b.id_evento DESC
                    LIMIT %s""", (limite,)).fetchall()
        return [{"fecha": f, "usuario": u, "mensaje": m, "accion": a, "glosa": g} for f, u, m, a, g in filas]


def abrir_repositorio(dsn: str | None, raiz_datos: Path | None = None,
                      raiz_modelos: Path | None = None) -> tuple[Repositorio, str]:
    """PostgreSQL si responde; si no, ``datos/sistema.json``. Devuelve (repositorio, aviso para mostrar)."""
    if dsn:
        try:
            return RepositorioBD(dsn, raiz_datos, raiz_modelos), ""
        except Exception as e:  # sin servidor, sin psycopg o sin tablas
            motivo = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
            return (Repositorio(raiz_datos, raiz_modelos),
                    f"Sin conexión a PostgreSQL ({motivo}). Usuarios y bitácora se guardan en datos\\sistema.json.")
    return Repositorio(raiz_datos, raiz_modelos), ""
