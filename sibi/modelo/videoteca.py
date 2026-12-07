"""Videoteca de señas LSB: los videos pregrabados del Pipeline B (RF-11, RF-14).

Todo vive en una carpeta (por defecto ``datos/videos_lsb``)::

    videos_lsb/indice.csv          glosa;archivo;sinonimos;origen
    videos_lsb/letras/A.png        letra estática: imagen PNG recortada a la mano
    videos_lsb/letras/J.mp4        letra con movimiento: video recortado a la mano
                                   (ambas se crean con scripts/crear_videos_letras.py)
    videos_lsb/palabras/HOLA.mp4   señas de palabras (se agregan desde Administración)

Los archivos se guardan con nombres sin tildes ni Ñ (``NIENIEO.mp4``) porque
OpenCV en Windows no abre rutas con esos caracteres; la glosa real (NIÑO) y
sus sinónimos quedan en ``indice.csv``. Si alguien copia a mano un video
``GRACIAS.mp4`` en la carpeta, también se usa: la glosa es el nombre del archivo.
"""
from __future__ import annotations

import csv
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

EXT_VIDEO = (".mp4", ".avi", ".mov", ".mkv", ".webm")
EXT_IMAGEN = (".png", ".jpg", ".jpeg", ".webp")  # letras estáticas: una sola imagen
EXT_MEDIOS = EXT_VIDEO + EXT_IMAGEN


def es_imagen(ruta) -> bool:
    return Path(ruta).suffix.lower() in EXT_IMAGEN
INDICE = "indice.csv"
CAMPOS = ["glosa", "archivo", "sinonimos", "origen"]


def normalizar_texto(texto: str) -> str:
    """Mayúsculas, sin tildes ni signos raros, pero conservando la Ñ."""
    texto = texto.upper().replace("Ñ", "\0")
    texto = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return texto.replace("\0", "Ñ")


def normalizar_glosa(texto: str) -> str:
    """«¡Por   favor!» -> «POR FAVOR»."""
    return " ".join(re.findall(r"[A-ZÑ0-9]+", normalizar_texto(texto)))


def nombre_archivo(glosa: str) -> str:
    """Nombre seguro para Windows/OpenCV: «NIÑO» -> «NIENIEO», «POR FAVOR» -> «POR_FAVOR»."""
    return normalizar_glosa(glosa).replace("Ñ", "ENIE").replace(" ", "_") or "SENA"


def glosa_de_archivo(stem: str) -> str:
    return normalizar_glosa(stem.replace("_", " ").replace("ENIE", "Ñ"))


@dataclass
class Entrada:
    glosa: str
    ruta: Path
    sinonimos: list[str] = field(default_factory=list)
    origen: str = "palabra"  # palabra, letra o carpeta

    @property
    def es_letra(self) -> bool:
        return self.origen == "letra"


class Videoteca:
    def __init__(self, carpeta: Path) -> None:
        self.carpeta = Path(carpeta)
        self._entradas: dict[str, Entrada] = {}
        self.recargar()

    # ------------------------------------------------------------------ lectura
    def recargar(self) -> None:
        entradas: dict[str, Entrada] = {}
        indice = self.carpeta / INDICE
        if indice.exists():
            with indice.open(encoding="utf-8-sig", newline="") as f:
                for fila in csv.DictReader(f, delimiter=";"):
                    glosa = normalizar_glosa(fila.get("glosa", ""))
                    ruta = self.carpeta / (fila.get("archivo") or "")
                    if not glosa or not ruta.is_file():
                        continue
                    sinonimos = [normalizar_glosa(s) for s in (fila.get("sinonimos") or "").split(",")]
                    entradas[glosa] = Entrada(glosa, ruta, [s for s in sinonimos if s and s != glosa],
                                              fila.get("origen") or "palabra")
        en_indice = {e.ruta.resolve() for e in entradas.values()}
        if self.carpeta.exists():
            for archivo in sorted(self.carpeta.rglob("*")):
                if archivo.suffix.lower() in EXT_MEDIOS and archivo.resolve() not in en_indice:
                    glosa = glosa_de_archivo(archivo.stem)
                    if glosa and glosa not in entradas:
                        origen = "letra" if archivo.parent.name.lower() == "letras" else "carpeta"
                        entradas[glosa] = Entrada(glosa, archivo, [], origen)
        self._entradas = entradas

    def entradas(self) -> list[Entrada]:
        return sorted(self._entradas.values(), key=lambda e: (e.es_letra, e.glosa))

    def buscar(self, glosa: str) -> Entrada | None:
        return self._entradas.get(normalizar_glosa(glosa))

    def palabras(self) -> list[Entrada]:
        return [e for e in self.entradas() if not e.es_letra]

    def letras(self) -> list[Entrada]:
        return [e for e in self.entradas() if e.es_letra]

    # ------------------------------------------------------------------ escritura
    def _guardar_indice(self) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        indice = self.carpeta / INDICE
        temporal = indice.with_suffix(".tmp")
        with temporal.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(CAMPOS)
            for e in self.entradas():
                w.writerow([e.glosa, e.ruta.relative_to(self.carpeta).as_posix(), ", ".join(e.sinonimos), e.origen])
        temporal.replace(indice)

    def agregar(self, glosa: str, video: Path, sinonimos: list[str] | str = "", origen: str = "palabra",
                mover: bool = False) -> Entrada:
        """Copia (o mueve) un video a la videoteca con su glosa. Si la glosa ya tenía video, lo reemplaza."""
        glosa = normalizar_glosa(glosa)
        if not glosa:
            raise ValueError("Escriba la palabra o frase de la seña.")
        video = Path(video)
        if not video.is_file():
            raise FileNotFoundError(f"No se encontró el video {video}.")
        if isinstance(sinonimos, str):
            sinonimos = sinonimos.replace(";", ",").split(",")
        sinonimos = [s for s in dict.fromkeys(normalizar_glosa(s) for s in sinonimos) if s and s != glosa]
        sub = "letras" if origen == "letra" else "palabras"
        destino = self.carpeta / sub / (nombre_archivo(glosa) + video.suffix.lower())
        destino.parent.mkdir(parents=True, exist_ok=True)
        anterior = self._entradas.get(glosa)
        if video.resolve() != destino.resolve():
            (shutil.move if mover else shutil.copy2)(str(video), str(destino))
        if anterior and anterior.ruta.resolve() != destino.resolve() and anterior.ruta.exists():
            anterior.ruta.unlink()
        entrada = Entrada(glosa, destino, sinonimos, origen)
        self._entradas[glosa] = entrada
        self._guardar_indice()
        return entrada

    def actualizar_sinonimos(self, glosa: str, sinonimos: list[str] | str) -> None:
        e = self.buscar(glosa)
        if not e:
            raise KeyError(glosa)
        if isinstance(sinonimos, str):
            sinonimos = sinonimos.replace(";", ",").split(",")
        e.sinonimos = [s for s in dict.fromkeys(normalizar_glosa(s) for s in sinonimos) if s and s != e.glosa]
        self._guardar_indice()

    def eliminar(self, glosa: str) -> None:
        e = self._entradas.pop(normalizar_glosa(glosa), None)
        if e and e.ruta.exists():
            e.ruta.unlink()
        self._guardar_indice()


def ruta_temporal_ascii(sufijo: str = ".mp4") -> Path:
    """Archivo temporal con ruta sin tildes, para que OpenCV pueda escribir en Windows."""
    carpeta = Path(tempfile.gettempdir())
    try:
        str(carpeta).encode("ascii")
    except UnicodeEncodeError:  # p. ej. C:\\Users\\Ñusta\\AppData\\Local\\Temp
        carpeta = Path("C:/SIBI_tmp") if Path("C:/").exists() else carpeta
        carpeta.mkdir(exist_ok=True)
    f = tempfile.NamedTemporaryFile(suffix=sufijo, delete=False, dir=carpeta)
    f.close()
    return Path(f.name)
