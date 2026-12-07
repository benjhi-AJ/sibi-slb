"""Datos de gestión: usuarios (entrenadores), estado de las señas, versiones y bitácora.

Se guardan en ``datos/sistema.json`` para que el sistema funcione sin
servidor (RNF-04). Las tablas equivalentes en PostgreSQL son ``usuario``,
``sena``, ``version_modelo`` y ``bitacora_entrenamiento``; el paso a la base
de datos queda para la siguiente versión sin cambiar la interfaz.

Primer uso: se crea el usuario ``admin`` con contraseña ``admin123`` (cámbiela).
A cada entrenador nuevo se le asigna como contraseña inicial su número de CI.
"""
from __future__ import annotations

import hashlib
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


class Repositorio:
    def __init__(self, raiz_datos: Path | None = None, raiz_modelos: Path | None = None) -> None:
        self.datos = Path(raiz_datos or RAIZ_REPO / "datos")
        self.modelos = Path(raiz_modelos or RAIZ_REPO / "modelos")
        self.landmarks = self.datos / "landmarks"
        self.archivo = self.datos / "sistema.json"
        self._s = self._cargar()
        if not self._s.usuarios:
            self.crear_usuario("Administrador", "admin", "administrador", contrasena="admin123")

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
        lista = [Usuario(**u) for u in self._s.usuarios]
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
        for u in self._s.usuarios:
            if u["id"] == id_:
                u.update({k: v for k, v in cambios.items() if k in Usuario.__dataclass_fields__ and k not in ("sal", "hash")})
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
        metas = self._meta_senas()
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

    def _meta_senas(self) -> dict[str, dict]:
        """glosa -> {estado, version, motivo}."""
        return self._s.senas

    def inactivas(self) -> set[str]:
        return {g for g, m in self._meta_senas().items() if m.get("estado") not in (None, "activa")}

    def _mover_al_archivo(self, glosa: str, carpeta: str) -> None:
        origen = self.landmarks / carpeta / glosa
        destino = self.datos / "archivo" / datetime.now().strftime("%Y%m%d-%H%M%S") / carpeta / glosa
        if origen.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origen), str(destino))

    def sincronizar_muestras(self) -> None:
        """Con PostgreSQL registra cada archivo de landmarks; con JSON no hace falta."""

    def poner_estado(self, glosa: str, estado: str, usuario: str, motivo: str = "") -> None:
        self._s.senas.setdefault(glosa, {})["estado"] = estado
        if motivo:
            self._s.senas[glosa]["motivo"] = motivo
        self.registrar(usuario, f"Cambió «{glosa}» a {estado}" + (f" · motivo: {motivo}" if motivo else ""))

    def archivar_sena(self, glosa: str, carpeta: str, usuario: str, motivo: str) -> None:
        """Elimina la seña del entrenamiento moviendo sus muestras a datos/archivo (30 días)."""
        self._mover_al_archivo(glosa, carpeta)
        self._s.senas.setdefault(glosa, {}).update({"estado": "archivada", "motivo": motivo})
        self.registrar(usuario, f"Eliminó la seña «{glosa}» · motivo: {motivo}")

    def renombrar_sena(self, glosa: str, nueva: str, carpeta: str, usuario: str) -> None:
        origen, destino = self.landmarks / carpeta / glosa, self.landmarks / carpeta / nueva
        if destino.exists():
            raise ValueError(f"Ya existe la seña «{nueva}».")
        if origen.exists():
            origen.rename(destino)
        self._s.senas[nueva] = self._s.senas.pop(glosa, {})
        self.registrar(usuario, f"Cambió la glosa «{glosa}» por «{nueva}»")

    def subir_version(self, glosa: str) -> int:
        meta = self._s.senas.setdefault(glosa, {})
        meta["version"] = meta.get("version", 1) + 1
        self._guardar()
        return meta["version"]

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
        self.registrar(usuario, f"Restauró la versión anterior del modelo {nombre.upper()}")

    # --- bitácora -------------------------------------------------------
    def registrar(self, usuario: str, mensaje: str) -> None:
        self._s.bitacora.insert(0, {"fecha": datetime.now().strftime("%d/%m %H:%M"), "usuario": usuario, "mensaje": mensaje})
        del self._s.bitacora[200:]
        self._guardar()

    def bitacora(self, limite: int = 50) -> list[dict]:
        return self._s.bitacora[:limite]
