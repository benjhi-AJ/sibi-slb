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


def _sin_duplicar(nombre: str) -> str:
    """«Aa» -> «A», «CHch» -> «CH», «LLll» -> «LL», «Ññ» -> «Ñ» (mayúscula + minúscula)."""
    n = nombre.strip()
    mitad = len(n) // 2
    if len(n) in (2, 4) and n[:mitad].isupper() and n[mitad:] == n[:mitad].lower():
        return n[:mitad]
    return n


def es_nombre_sena(nombre: str) -> bool:
    return bool(PATRON_SENA.match(_sin_duplicar(nombre)))


def normalizar_sena(nombre: str) -> str:
    return _sin_duplicar(nombre).upper()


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


def orden_natural(nombre: str) -> list:
    """Clave de orden como el Explorador de Windows: «Nueva carpeta (2)» antes que «(10)»."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nombre)]


def posiciones_personas(raiz: Path) -> dict[tuple[str, str], str]:
    """{(carpeta_sena, subcarpeta): "Est01"} según la posición de la subcarpeta dentro de cada seña.

    La primera subcarpeta de A es el mismo estudiante que la primera de B, y así sucesivamente.
    """
    res = {}
    for d in raiz.iterdir():
        if d.is_dir() and es_nombre_sena(d.name):
            subs = sorted((x.name for x in d.iterdir() if x.is_dir()), key=orden_natural)
            for i, nombre in enumerate(subs, start=1):
                res[(d.name, nombre)] = f"Est{i:02d}"
    return res


def inventariar(raiz: Path, estructura: str = "auto", patron_persona: str | None = None,
                por_posicion: bool = False) -> Inventario:
    """Lista todas las fotos y videos con su seña y persona.

    ``por_posicion``: en la organización seña/persona, la persona es la posición de la
    subcarpeta (Est01, Est02...) y no su nombre.
    """
    raiz = Path(raiz)
    if estructura == "auto":
        estructura = detectar_estructura(raiz)
    inv = Inventario(estructura=estructura)
    posiciones = posiciones_personas(raiz) if por_posicion and estructura == "sena/persona" else {}
    for ruta in sorted(raiz.rglob("*")):
        if not ruta.is_file():
            continue
        tipo = _tipo(ruta)
        partes = ruta.relative_to(raiz).parts
        if tipo is None:
            inv.ignorados.append(ruta)
            continue
        if estructura == "sena/persona" and len(partes) >= 3:
            sena, persona = partes[0], posiciones.get((partes[0], partes[1]), partes[1])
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


COLUMNAS_REGISTRO = ["id_muestra", "fecha_captura", "origen", "usuario", "tipo", "glosa", "participante",
                     "ruta_npy", "fila_inicio", "fila_fin", "cantidad"]


def registrar_muestras(raiz_landmarks: Path, filas: list[dict]) -> list[dict]:
    """Agrega filas a ``muestras.csv``: el identificador de cada lote de landmarks guardado.

    Solo se guardan landmarks (nunca fotos ni video). Cada fila dice qué filas del
    ``.npy`` corresponden a esa captura, quién la hizo y cuándo; sus columnas siguen
    la tabla ``muestra_dataset`` del esquema de PostgreSQL para migrarla después.
    """
    import csv
    from datetime import datetime

    ruta = Path(raiz_landmarks) / "muestras.csv"
    nuevo = not ruta.exists()
    siguiente = 1
    if not nuevo:
        with open(ruta, encoding="utf-8") as f:
            ids = [int(r["id_muestra"]) for r in csv.DictReader(f) if r.get("id_muestra", "").isdigit()]
        siguiente = max(ids + [0]) + 1
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escritas = []
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS_REGISTRO)
        if nuevo:
            w.writeheader()
        for fila in filas:
            fila = {"fecha_captura": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **fila}
            fila["id_muestra"] = siguiente
            fila["cantidad"] = int(fila["fila_fin"]) - int(fila["fila_inicio"])
            limpia = {k: fila.get(k, "") for k in COLUMNAS_REGISTRO}
            w.writerow(limpia)
            escritas.append(limpia)
            siguiente += 1
    return escritas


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


def particion_de(persona: str, particion: dict[str, list[str]], indice_local: int) -> str:
    """Partición de una persona. Las que no están en particion.json (capturadas desde la
    app, códigos C01, C02...) se reparten dentro de cada seña: de cada 5, 3 a
    entrenamiento, 1 a validación y 1 a prueba."""
    for nombre, lista in particion.items():
        if persona in lista:
            return nombre
    # Datos de UNA sola persona repartidos por repetición (videos de señas dinámicas,
    # scripts/segmentar_dinamicas.py): V01.npy, V01-val.npy y V01-pru.npy.
    if persona.endswith("-val"):
        return "validacion"
    if persona.endswith("-pru"):
        return "prueba"
    if persona.endswith("-ent"):
        return "entrenamiento"
    return {3: "validacion", 4: "prueba"}.get(indice_local % 5, "entrenamiento")


def cargar_particiones(raiz_landmarks: Path, tipo: str, excluir: set[str] | None = None):
    """Carga entrenamiento, validación y prueba de una vez.

    Devuelve ({"entrenamiento": (X, y), ...}, etiquetas). ``excluir``: glosas
    desactivadas o archivadas, que no se entrenan.
    """
    raiz_landmarks = Path(raiz_landmarks)
    try:
        particion = cargar_particion(raiz_landmarks)
    except FileNotFoundError:
        particion = {"entrenamiento": [], "validacion": [], "prueba": []}
    base = raiz_landmarks / tipo
    etiquetas = sorted(d.name for d in base.iterdir() if d.is_dir() and d.name not in (excluir or set())) \
        if base.exists() else []
    partes: dict[str, tuple[list, list]] = {p: ([], []) for p in ("entrenamiento", "validacion", "prueba")}
    for i, sena in enumerate(etiquetas):
        archivos = sorted((base / sena).glob("*.npy"))
        nuevas = [a.stem for a in archivos if not any(a.stem in l for l in particion.values())]
        for archivo in archivos:
            datos = np.load(archivo)
            if not len(datos):
                continue
            idx = nuevas.index(archivo.stem) if archivo.stem in nuevas else 0
            p = particion_de(archivo.stem, particion, idx)
            partes[p][0].append(datos)
            partes[p][1].append(np.full(len(datos), i, dtype=np.int64))
    forma = (0, 63) if tipo == "estaticas" else (0, 30, 63)
    res = {}
    for p, (xs, ys) in partes.items():
        res[p] = (np.concatenate(xs).astype(np.float32), np.concatenate(ys)) if xs \
            else (np.zeros(forma, np.float32), np.zeros(0, np.int64))
    return res, etiquetas
