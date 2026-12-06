"""Lectura del dataset crudo y del dataset de landmarks.

Dataset crudo (solo en la computadora del autor, NO se sube a GitHub):
carpetas por seña (A ... Z, 1 ... 10). Se aceptan tres organizaciones:

* ``sena/persona``: ``A/Juan/foto1.jpg``  (recomendada)
* ``persona/sena``: ``Juan/A/foto1.jpg``
* ``sena`` plana:   ``A/juan_01.jpg`` (la persona sale del nombre del archivo
  con ``--patron-persona``; si no, todo queda como una sola persona y no se
  puede separar por persona).

Dataset de landmarks (liviano, generado por ``scripts/extraer_landmarks.py``):

    datos/landmarks/
        estaticas/<SENA>/<P01>.npy     forma (N, 63)
        dinamicas/<SENA>/<P01>.npy     forma (M, 30, 63)
        indice.csv                     un renglón por persona y seña
        particion.json                 personas de entrenamiento, validación y prueba
"""
from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

EXT_IMAGEN = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
EXT_VIDEO = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".3gp", ".m4v", ".wmv"}
PATRON_SENA = re.compile(r"^([A-Za-zÑñ]{1,2}|[Cc][Hh]|[Ll][Ll]|[Rr][Rr]|\d{1,2})$")
MINIMO_PERSONAS = 5


def es_nombre_sena(nombre: str) -> bool:
    return bool(PATRON_SENA.match(nombre.strip()))


def normalizar_sena(nombre: str) -> str:
    return nombre.strip().upper()


@dataclass
class Archivo:
    ruta: Path
    sena: str
    persona: str
    tipo: str  # "imagen" o "video"


@dataclass
class Inventario:
    estructura: str
    archivos: list[Archivo] = field(default_factory=list)
    ignorados: list[Path] = field(default_factory=list)

    def conteo(self) -> dict[tuple[str, str], dict[str, int]]:
        tabla: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"imagen": 0, "video": 0})
        for a in self.archivos:
            tabla[(a.sena, a.persona)][a.tipo] += 1
        return dict(tabla)

    def personas_por_sena(self) -> dict[str, set[str]]:
        res: dict[str, set[str]] = defaultdict(set)
        for a in self.archivos:
            res[a.sena].add(a.persona)
        return dict(res)


def _tipo(ruta: Path) -> str | None:
    ext = ruta.suffix.lower()
    if ext in EXT_IMAGEN:
        return "imagen"
    if ext in EXT_VIDEO:
        return "video"
    return None


def detectar_estructura(raiz: Path) -> str:
    """Adivina la organización de carpetas mirando los dos primeros niveles."""
    subdirs = [d for d in raiz.iterdir() if d.is_dir() and not d.name.startswith(".")]
    if not subdirs:
        raise ValueError(f"La carpeta {raiz} no tiene subcarpetas.")
    proporcion = sum(es_nombre_sena(d.name) for d in subdirs) / len(subdirs)
    if proporcion >= 0.6:
        tiene_subcarpetas = any(
            any(x.is_dir() for x in d.iterdir()) for d in subdirs if es_nombre_sena(d.name)
        )
        return "sena/persona" if tiene_subcarpetas else "sena"
    nietos = [n for d in subdirs for n in d.iterdir() if n.is_dir()]
    if nietos and sum(es_nombre_sena(n.name) for n in nietos) / len(nietos) >= 0.6:
        return "persona/sena"
    raise ValueError(
        "No se reconoce la organización de carpetas. Use --estructura "
        "sena/persona, persona/sena o sena."
    )


def persona_desde_nombre(nombre: str, patron: str | None) -> str:
    if not patron:
        return "SIN_PERSONA"
    m = re.search(patron, nombre)
    if not m:
        return "SIN_PERSONA"
    return m.group("persona") if "persona" in m.re.groupindex else m.group(1)


def inventariar(raiz: Path, estructura: str = "auto", patron_persona: str | None = None) -> Inventario:
    """Lista todas las fotos y videos con su seña y persona."""
    raiz = Path(raiz)
    if estructura == "auto":
        estructura = detectar_estructura(raiz)
    inv = Inventario(estructura=estructura)
    for ruta in sorted(raiz.rglob("*")):
        if not ruta.is_file():
            continue
        tipo = _tipo(ruta)
        partes = ruta.relative_to(raiz).parts
        if tipo is None:
            inv.ignorados.append(ruta)
            continue
        if estructura == "sena/persona" and len(partes) >= 3:
            sena, persona = partes[0], partes[1]
        elif estructura == "persona/sena" and len(partes) >= 3:
            persona, sena = partes[0], partes[1]
        elif estructura == "sena" and len(partes) >= 2:
            sena, persona = partes[0], persona_desde_nombre(ruta.stem, patron_persona)
        else:
            inv.ignorados.append(ruta)
            continue
        if not es_nombre_sena(sena):
            inv.ignorados.append(ruta)
            continue
        inv.archivos.append(Archivo(ruta, normalizar_sena(sena), persona.strip(), tipo))
    return inv


def anonimizar(personas: list[str]) -> dict[str, str]:
    """Asigna códigos P01, P02, ... en orden alfabético (RNF-08)."""
    return {p: f"P{i:02d}" for i, p in enumerate(sorted(set(personas)), start=1)}


def particionar_personas(
    personas: list[str], prop_val: float = 0.15, prop_prueba: float = 0.15, semilla: int = 42
) -> dict[str, list[str]]:
    """Separa PERSONAS (no fotos) en entrenamiento, validación y prueba.

    Así una misma persona nunca aparece en dos particiones y la exactitud mide
    cómo funciona el modelo con gente que no vio. Con 5 personas: 3, 1 y 1.
    """
    lista = sorted(set(personas))
    if len(lista) < 3:
        raise ValueError("Se necesitan al menos 3 personas para separar entrenamiento, validación y prueba.")
    random.Random(semilla).shuffle(lista)
    n = len(lista)
    n_prueba = max(1, round(n * prop_prueba))
    n_val = max(1, round(n * prop_val))
    return {
        "prueba": sorted(lista[:n_prueba]),
        "validacion": sorted(lista[n_prueba : n_prueba + n_val]),
        "entrenamiento": sorted(lista[n_prueba + n_val :]),
    }


def cargar_particion(raiz_landmarks: Path) -> dict[str, list[str]]:
    return json.loads((Path(raiz_landmarks) / "particion.json").read_text(encoding="utf-8"))


def cargar_conjunto(
    raiz_landmarks: Path, tipo: str, personas: list[str]
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Carga X, y y la lista de etiquetas para las personas indicadas.

    ``tipo`` es "estaticas" (X de forma (N, 63)) o "dinamicas" (N, 30, 63).
    Las etiquetas se ordenan alfabéticamente para que sean estables.
    """
    base = Path(raiz_landmarks) / tipo
    etiquetas = sorted(d.name for d in base.iterdir() if d.is_dir()) if base.exists() else []
    xs, ys = [], []
    for i, sena in enumerate(etiquetas):
        for persona in personas:
            archivo = base / sena / f"{persona}.npy"
            if archivo.exists():
                datos = np.load(archivo)
                if len(datos):
                    xs.append(datos)
                    ys.append(np.full(len(datos), i, dtype=np.int64))
    if not xs:
        forma = (0, 63) if tipo == "estaticas" else (0, 30, 63)
        return np.zeros(forma, np.float32), np.zeros(0, np.int64), etiquetas
    return np.concatenate(xs).astype(np.float32), np.concatenate(ys), etiquetas
