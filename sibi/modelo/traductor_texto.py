"""Pipeline B: texto (o voz ya transcrita) -> lista de videos en LSB (RF-09 a RF-12).

Orden de búsqueda para cada entrada:

1. Frase completa por similitud semántica (Sentence-BERT + pgvector), si la
   base de datos y el modelo están disponibles y la similitud supera el umbral.
2. Palabra por palabra, por glosa exacta (sin tildes ni mayúsculas).
3. Si una palabra no tiene seña, se deletrea con los videos de las letras
   (dactilología), si existen.

Funciona también SIN base de datos: busca en ``carpeta_videos`` un archivo con el
nombre de la glosa: video para señas con movimiento (``HOLA.mp4``, ``J.mp4``) o
imagen para las estáticas (``A.webp``), que se muestra durante unos segundos.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from . import bd

MODELO_SBERT = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"  # 768 dimensiones
UMBRAL_SIMILITUD = 0.75
EXT_VIDEO = (".mp4", ".avi", ".mov", ".mkv", ".webm")
EXT_IMAGEN = (".webp", ".png", ".jpg", ".jpeg")  # señas estáticas: una imagen recortada a la mano
EXT_SENA = EXT_VIDEO + EXT_IMAGEN


def normalizar_texto(texto: str) -> str:
    """Mayúsculas y sin tildes, pero conservando la Ñ."""
    texto = texto.upper().replace("Ñ", "\0")
    texto = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return texto.replace("\0", "Ñ")


def palabras(texto: str) -> list[str]:
    return re.findall(r"[A-ZÑ0-9]+", normalizar_texto(texto))


@dataclass
class Segmento:
    glosa: str
    ruta_video: str
    id_sena: int | None = None
    similitud: float | None = None


class TraductorTexto:
    def __init__(self, carpeta_videos: Path, dsn: str | None = None, usar_sbert: bool = True) -> None:
        self.carpeta_videos = Path(carpeta_videos)
        self.dsn = dsn
        self._sbert = None
        self._usar_sbert = usar_sbert
        self._diccionario: dict[str, tuple[int | None, str]] = {}
        self.recargar()

    def recargar(self) -> None:
        """Lee las glosas de la carpeta de videos y, si hay conexión, de la base de datos."""
        dicc: dict[str, tuple[int | None, str]] = {}
        if self.carpeta_videos.exists():
            for archivo in self.carpeta_videos.rglob("*"):
                if archivo.suffix.lower() in EXT_SENA:
                    dicc.setdefault(normalizar_texto(archivo.stem), (None, str(archivo)))
        if self.dsn:
            try:
                with bd.conectar(self.dsn) as con:
                    for glosa, (id_sena, ruta) in bd.glosas_con_video(con).items():
                        ruta_abs = Path(ruta) if Path(ruta).is_absolute() else bd.RAIZ_REPO / ruta
                        dicc[normalizar_texto(glosa)] = (id_sena, str(ruta_abs))
            except Exception as e:  # sin base de datos se sigue con la carpeta
                print(f"Aviso: no se pudo leer la base de datos ({e}). Se usan solo los videos locales.")
                self.dsn = None
        self._diccionario = dicc

    def _embedding(self, texto: str):
        if not self._usar_sbert:
            return None
        if self._sbert is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._sbert = SentenceTransformer(MODELO_SBERT)
            except Exception:
                self._usar_sbert = False
                return None
        return self._sbert.encode(texto, normalize_embeddings=True)

    def vocabulario(self) -> list[str]:
        """Palabras con video (sin las letras sueltas del alfabeto)."""
        return sorted(g for g in self._diccionario if len(g) > 2 and not g.isdigit())

    def traducir(self, texto: str) -> list[Segmento]:
        texto = texto.strip()
        if not texto:
            return []
        if self.dsn:
            emb = self._embedding(texto)
            if emb is not None:
                try:
                    with bd.conectar(self.dsn) as con:
                        filas = bd.buscar_por_embedding(con, emb)
                    if filas and filas[0][3] >= UMBRAL_SIMILITUD:
                        id_sena, glosa, ruta, sim = filas[0]
                        return [Segmento(glosa, ruta, id_sena, float(sim))]
                except Exception as e:
                    print(f"Aviso: búsqueda semántica no disponible ({e}).")
        segmentos: list[Segmento] = []
        for palabra in palabras(texto):
            if palabra in self._diccionario:
                id_sena, ruta = self._diccionario[palabra]
                segmentos.append(Segmento(palabra, ruta, id_sena, 1.0))
                continue
            for letra in self._deletrear(palabra):
                if letra in self._diccionario:
                    id_sena, ruta = self._diccionario[letra]
                    segmentos.append(Segmento(letra, ruta, id_sena, None))
        return segmentos

    @staticmethod
    def _deletrear(palabra: str) -> list[str]:
        """Separa en letras de la LSB, respetando CH, LL y RR y los números 1 a 10."""
        if palabra.isdigit():
            return [palabra] if 1 <= int(palabra) <= 10 else list(palabra)
        return re.findall(r"CH|LL|RR|.", palabra)
