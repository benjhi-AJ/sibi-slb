"""Datos de gestión: usuarios (entrenadores), estado de las señas, versiones y bitácora.

Con base de datos (``dsn``): PostgreSQL es la fuente principal. Al abrir la app se
leen de la base los usuarios, el estado de las señas y la bitácora, y cada cambio
se escribe en la base (tablas ``usuario``, ``sena``, ``muestra_dataset``,
``version_modelo``, ``metrica_clase`` y ``bitacora_entrenamiento``).

``datos/sistema.json`` queda como copia local: si la base no responde, la app
sigue funcionando con esa copia (RNF-04) y guarda cada cambio como «pendiente»;
los pendientes se aplican en la base la próxima vez que haya conexión.

Primer uso: se crea el usuario ``admin`` con contraseña ``admin123`` (cámbiela).
A cada entrenador nuevo se le asigna como contraseña inicial su número de CI.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

RAIZ_REPO = Path(__file__).resolve().parents[2]
ESTADOS_SENA = ("activa", "inactiva", "en_revision", "rechazada", "archivada")


def _hash(contrasena: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal), 200_000).hex()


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

    @property
    def certificacion(self) -> str:
        if not self.vence:
            return "Sin certificado"
        vencido = self.vence < datetime.now().strftime("%Y-%m")
        mes = f"{self.vence[5:7]}/{self.vence[:4]}"
        return f"Vencida ({mes})" if vencido else f"Vigente hasta {mes}"


@dataclass
class Sistema:
    usuarios: list[dict] = field(default_factory=list)
    senas: dict[str, dict] = field(default_factory=dict)  # glosa -> {estado, motivo, version}
    bitacora: list[dict] = field(default_factory=list)
    pendientes: list[dict] = field(default_factory=list)  # cambios aún no escritos en la base


class Repositorio:
    def __init__(self, raiz_datos: Path | None = None, raiz_modelos: Path | None = None,
                 dsn: str | None = None) -> None:
        self.datos = Path(raiz_datos or RAIZ_REPO / "datos")
        self.modelos = Path(raiz_modelos or RAIZ_REPO / "modelos")
        self.landmarks = self.datos / "landmarks"
        self.archivo = self.datos / "sistema.json"
        self.dsn = dsn
        self.en_linea = False  # True si la última operación con la base funcionó
        self.aviso_bd = ""  # motivo por el que no hay conexión (para mostrar al usuario)
        self._s = self._cargar()
        if dsn:
            self.sincronizar()
        if not self._s.usuarios:
            self.crear_usuario("Administrador", "admin", "administrador", contrasena="admin123")

    # --- persistencia ---------------------------------------------------
    def _cargar(self) -> Sistema:
        if self.archivo.exists():
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            return Sistema(d.get("usuarios", []), d.get("senas", {}), d.get("bitacora", []), d.get("pendientes", []))
        return Sistema()

    # --- base de datos --------------------------------------------------
    def _conectar(self):
        import psycopg

        return psycopg.connect(self.dsn, connect_timeout=3)

    def sincronizar(self) -> bool:
        """Aplica los cambios pendientes y trae de la base el estado actual. True si hubo conexión."""
        from . import repositorio_bd as rbd

        try:
            with self._conectar() as con:
                for p in list(self._s.pendientes):
                    with con.transaction():
                        rbd.aplicar(con, p["op"], p["datos"])
                    self._s.pendientes.remove(p)
                estado = rbd.leer_estado(con)
        except Exception as e:  # sin base: se sigue con la copia local
            self.en_linea, self.aviso_bd = False, str(e).splitlines()[0][:160]
            self._guardar()
            return False
        self.en_linea, self.aviso_bd = True, ""
        if estado["usuarios"]:
            self._s.usuarios = estado["usuarios"]
        self._s.senas = estado["senas"]
        self._s.bitacora = estado["bitacora"]
        self._guardar()
        return True

    def _espejo(self, op: str, **datos):
        """Escribe la operación en la base; si no se puede, la deja pendiente. Devuelve lo que
        devuelve la operación (por ejemplo, el id del usuario) o None."""
        if not self.dsn:
            return None
        from . import repositorio_bd as rbd

        if self.en_linea or not self._s.pendientes:
            try:
                with self._conectar() as con:
                    resultado = rbd.aplicar(con, op, datos)
                self.en_linea = True
                return resultado
            except Exception as e:
                self.en_linea, self.aviso_bd = False, str(e).splitlines()[0][:160]
        self._s.pendientes.append({"op": op, "datos": datos})
        self._guardar()
        return None

    @property
    def pendientes(self) -> int:
        return len(self._s.pendientes)

    def _guardar(self) -> None:
        self.datos.mkdir(parents=True, exist_ok=True)
        tmp = self.archivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self._s), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.archivo)

    # --- usuarios -------------------------------------------------------
    def usuarios(self, rol: str | None = None) -> list[Usuario]:
        lista = [Usuario(**u) for u in self._s.usuarios]
        return [u for u in lista if rol is None or u.rol == rol]

    def crear_usuario(self, nombres: str, usuario: str, rol: str, contrasena: str, **extra) -> Usuario:
        if any(u["usuario"].lower() == usuario.lower() for u in self._s.usuarios):
            raise ValueError(f"Ya existe el usuario «{usuario}».")
        sal = os.urandom(16).hex()
        nuevo = Usuario(id=max([u["id"] for u in self._s.usuarios] + [0]) + 1, nombres=nombres, usuario=usuario,
                        rol=rol, sal=sal, hash=_hash(contrasena, sal), **extra)
        id_bd = self._espejo("usuario", **asdict(nuevo))
        if id_bd is not None and not any(u["id"] == id_bd for u in self._s.usuarios):
            nuevo.id = id_bd  # con conexión, el id es el de la base
        self._s.usuarios.append(asdict(nuevo))
        self._guardar()
        return nuevo

    def actualizar_usuario(self, id_: int, **cambios) -> None:
        for u in self._s.usuarios:
            if u["id"] == id_:
                u.update({k: v for k, v in cambios.items() if k in Usuario.__dataclass_fields__ and k not in ("sal", "hash")})
                self._espejo("usuario", **u)
        self._guardar()

    def contrasena_correcta(self, id_: int, contrasena: str) -> bool:
        u = next((u for u in self._s.usuarios if u["id"] == id_), None)
        return u is not None and hmac.compare_digest(u["hash"], _hash(contrasena, u["sal"]))

    def contrasena_inicial(self, id_: int) -> bool:
        """True si aún usa la contraseña de fábrica (admin123) o su CI: conviene cambiarla."""
        u = next((u for u in self._s.usuarios if u["id"] == id_), None)
        return u is not None and any(self.contrasena_correcta(id_, c) for c in ("admin123", u.get("ci") or "") if c)

    def cambiar_contrasena(self, id_: int, nueva: str) -> None:
        for u in self._s.usuarios:
            if u["id"] == id_:
                u["sal"] = os.urandom(16).hex()
                u["hash"] = _hash(nueva, u["sal"])
                self._espejo("usuario", **u)
        self._guardar()

    def autenticar(self, usuario: str, contrasena: str, rol: str) -> Usuario:
        """Devuelve el usuario o lanza ValueError con un mensaje para mostrar."""
        for u in self.usuarios():
            if usuario.lower() in (u.usuario.lower(), u.correo.lower()) and u.hash == _hash(contrasena, u.sal):
                if not u.activo:
                    raise ValueError("Esta cuenta está desactivada. Pida ayuda al administrador.")
                if rol == "administrador" and u.rol != "administrador":
                    raise ValueError("Esta cuenta no tiene rol de administrador.")
                return u
        raise ValueError("Usuario o contraseña incorrectos.")

    # --- señas ----------------------------------------------------------
    def senas(self) -> list[dict]:
        """Señas con datos capturados: glosa, tipo, muestras, personas, versión y estado."""
        filas: dict[str, dict] = {}
        for tipo, carpeta in (("Estática", "estaticas"), ("Con movimiento", "dinamicas")):
            for d in sorted((self.landmarks / carpeta).glob("*")) if (self.landmarks / carpeta).exists() else []:
                if not d.is_dir() or d.name.startswith("_"):  # «_nada»: clase auxiliar, no es una seña
                    continue
                n, quienes = 0, set()
                for npy in d.glob("*.npy"):
                    m = len(np.load(npy, mmap_mode="r"))
                    n += m
                    if m:
                        quienes.add(npy.stem.split("-")[0])  # V01, V01-val, V01-pru: la misma persona
                personas = len(quienes)
                meta = self._s.senas.get(d.name, {})
                filas[d.name] = {"glosa": d.name, "tipo": tipo, "carpeta": carpeta, "muestras": n,
                                 "personas": personas, "version": meta.get("version", 1),
                                 "estado": meta.get("estado", "activa")}
        return sorted(filas.values(), key=lambda f: (f["tipo"] != "Estática", f["glosa"]))

    def inactivas(self) -> set[str]:
        return {g for g, m in self._s.senas.items() if m.get("estado") not in (None, "activa")}

    def _tipo_de(self, glosa: str) -> str:
        return "dinamicas" if (self.landmarks / "dinamicas" / glosa).exists() else "estaticas"

    def poner_estado(self, glosa: str, estado: str, usuario: str, motivo: str = "") -> None:
        self._s.senas.setdefault(glosa, {})["estado"] = estado
        if motivo:
            self._s.senas[glosa]["motivo"] = motivo
        self._espejo("estado_sena", glosa=glosa, tipo=self._tipo_de(glosa), estado=estado, motivo=motivo,
                     usuario=usuario)
        self.registrar(usuario, f"Cambió «{glosa}» a {estado}" + (f" · motivo: {motivo}" if motivo else ""))

    def archivar_sena(self, glosa: str, carpeta: str, usuario: str, motivo: str) -> None:
        """Elimina la seña del entrenamiento moviendo sus muestras a datos/archivo (se pueden restaurar a mano)."""
        origen = self.landmarks / carpeta / glosa
        destino = self.datos / "archivo" / datetime.now().strftime("%Y%m%d-%H%M%S") / carpeta / glosa
        if origen.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origen), str(destino))
        self._s.senas.setdefault(glosa, {}).update({"estado": "archivada", "motivo": motivo})
        self._espejo("estado_sena", glosa=glosa, tipo=carpeta, estado="archivada", motivo=motivo, usuario=usuario)
        self.registrar(usuario, f"Eliminó la seña «{glosa}» · motivo: {motivo}")

    def renombrar_sena(self, glosa: str, nueva: str, carpeta: str, usuario: str) -> None:
        origen, destino = self.landmarks / carpeta / glosa, self.landmarks / carpeta / nueva
        if destino.exists():
            raise ValueError(f"Ya existe la seña «{nueva}».")
        if origen.exists():
            origen.rename(destino)
        self._s.senas[nueva] = self._s.senas.pop(glosa, {})
        self._espejo("renombrar_sena", glosa=glosa, nueva=nueva, carpeta=carpeta)
        self.registrar(usuario, f"Cambió la glosa «{glosa}» por «{nueva}»")

    def subir_version(self, glosa: str) -> int:
        meta = self._s.senas.setdefault(glosa, {})
        meta["version"] = meta.get("version", 1) + 1
        self._espejo("version_sena", glosa=glosa, tipo=self._tipo_de(glosa), version=meta["version"])
        self._guardar()
        return meta["version"]

    # --- muestras (solo identificadores; los landmarks quedan en los .npy) -----
    def registrar_muestras(self, filas: list[dict]) -> None:
        """Anota las muestras en datos/landmarks/muestras.csv y en la tabla muestra_dataset."""
        from . import dataset as ds

        escritas = ds.registrar_muestras(self.landmarks, filas)
        try:
            particion = ds.cargar_particion(self.landmarks)
        except FileNotFoundError:
            particion = {}
        for f in escritas:
            carpeta = self.landmarks / f["tipo"] / f["glosa"]
            nuevas = [a.stem for a in sorted(carpeta.glob("*.npy"))
                      if not any(a.stem in lista for lista in particion.values())]
            idx = nuevas.index(f["participante"]) if f["participante"] in nuevas else 0
            self._espejo("muestra", **{k: v for k, v in f.items()},
                         particion=ds.particion_de(f["participante"], particion, idx))

    # --- versiones de modelo ----------------------------------------------
    def registrar_version(self, nombre: str, usuario: str) -> None:
        """Anota en la base la versión vigente del modelo (mlp o gru) con sus métricas por seña."""
        meta = self.modelos / f"{nombre}.json"
        if not meta.exists():
            return
        info = json.loads(meta.read_text(encoding="utf-8"))
        res = info.get("resultado", {})
        self._espejo("version_modelo", tipo_modelo=nombre.upper(), numero=int(info.get("version", 1)),
                     ruta_keras=f"modelos/{nombre}.keras",
                     exactitud_global=float(info.get("metricas", {}).get("exactitud_prueba", 0.0)),
                     exactitud_clases_previas=res.get("previas_nuevo"),
                     por_clase=info.get("metricas", {}).get("por_clase", []), usuario=usuario, activa=True,
                     observacion=info.get("observacion"))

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
        actual = self.modelos / f"{nombre}.json"
        if actual.exists():
            numero = json.loads(actual.read_text(encoding="utf-8")).get("version", 1)
            self._espejo("version_activa", tipo_modelo=nombre.upper(), numero=int(numero))
        self.registrar(usuario, f"Restauró la versión anterior del modelo {nombre.upper()}")

    # --- bitácora -------------------------------------------------------
    def registrar(self, usuario: str, mensaje: str) -> None:
        ahora = datetime.now()
        self._s.bitacora.insert(0, {"fecha": ahora.strftime("%d/%m %H:%M"), "usuario": usuario, "mensaje": mensaje})
        del self._s.bitacora[200:]
        self._espejo("bitacora", usuario=usuario, mensaje=mensaje, fecha_hora=ahora.strftime("%Y-%m-%d %H:%M:%S"))
        self._guardar()

    def bitacora(self, limite: int = 50) -> list[dict]:
        return self._s.bitacora[:limite]
