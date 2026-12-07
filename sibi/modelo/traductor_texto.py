"""Pipeline B: texto (o voz ya transcrita) -> lista de videos en LSB (RF-09 a RF-12).

Para cada frase:

1. Se buscan, de izquierda a derecha, las glosas y sinónimos más largos que
   coincidan exactamente (así «por favor» es UNA seña y no se deletrea).
   También se prueban variantes simples: plural y femenino («casas» -> CASA).
2. Lo que quede sin seña se busca por significado (Sentence-BERT): primero el
   tramo completo y luego palabra por palabra («te agradezco» -> GRACIAS).
   Se usa PostgreSQL + pgvector si está configurado y, si no, una búsqueda
   local con los mismos embeddings de 768 dimensiones.
3. Si una palabra no tiene seña, se deletrea con los videos de las letras.

Los videos vienen de la videoteca (``datos/videos_lsb``, ver videoteca.py) y,
si hay conexión, de la tabla video_sena de la base de datos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import bd
from .videoteca import EXT_VIDEO, Videoteca, normalizar_glosa, normalizar_texto  # noqa: F401

MODELO_SBERT = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"  # 768 dimensiones
UMBRAL_SIMILITUD = 0.75  # tramo de varias palabras
UMBRAL_PALABRA = 0.80  # una palabra suelta: más exigente para no inventar señas
MAX_PALABRAS_GLOSA = 5


def palabras(texto: str) -> list[str]:
    return re.findall(r"[A-ZÑ0-9]+", normalizar_texto(texto))


def variantes(palabra: str) -> list[str]:
    """Formas simples para buscar en el diccionario: plural y femenino."""
    res = [palabra]
    if len(palabra) > 3:
        if palabra.endswith("ES"):
            res.append(palabra[:-2])
        if palabra.endswith("S"):
            res.append(palabra[:-1])
        if palabra.endswith("AS"):
            res.append(palabra[:-2] + "O")
        if palabra.endswith("A"):
            res.append(palabra[:-1] + "O")
    return list(dict.fromkeys(res))


@dataclass
class Segmento:
    glosa: str
    ruta_video: str
    id_sena: int | None = None
    similitud: float | None = None  # 1.0 exacta, <1 por significado, None deletreo
    texto: str = ""  # lo que escribió el oyente para esta seña


class TraductorTexto:
    def __init__(self, carpeta_videos: Path, dsn: str | None = None, usar_sbert: bool = True) -> None:
        self.carpeta_videos = Path(carpeta_videos)
        self.dsn = dsn
        self._sbert = None
        self._usar_sbert = usar_sbert
        self._diccionario: dict[str, tuple[int | None, str, str]] = {}  # frase -> (id, ruta, glosa)
        self._letras: dict[str, tuple[int | None, str]] = {}
        self._indice_semantico = None  # (frases, glosas, matriz)
        self.videoteca = Videoteca(self.carpeta_videos)
        self.recargar()

    def recargar(self) -> None:
        """Lee la videoteca y, si hay conexión, las señas con video de la base de datos."""
        self.videoteca.recargar()
        dicc: dict[str, tuple[int | None, str, str]] = {}
        letras: dict[str, tuple[int | None, str]] = {}
        for e in self.videoteca.entradas():
            if e.es_letra or (len(e.glosa) <= 2 and " " not in e.glosa and not e.glosa.isdigit()):
                letras.setdefault(e.glosa, (None, str(e.ruta)))
            if e.es_letra:
                continue
            for frase in [e.glosa, *e.sinonimos]:
                dicc.setdefault(frase, (None, str(e.ruta), e.glosa))
        if self.dsn:
            try:
                with bd.conectar(self.dsn) as con:
                    for glosa, (id_sena, ruta) in bd.glosas_con_video(con).items():
                        g = normalizar_glosa(glosa)
                        ruta = self._ruta_absoluta(ruta)
                        if g in letras:
                            letras[g] = (id_sena, ruta)
                        elif g in dicc:
                            dicc[g] = (id_sena, ruta, dicc[g][2])
                        else:
                            dicc[g] = (id_sena, ruta, g)
            except Exception as e:  # sin base de datos se sigue con la videoteca
                print(f"Aviso: no se pudo leer la base de datos ({e}). Se usan solo los videos locales.")
                self.dsn = None
        for numero in [g for g in dicc if g.isdigit()]:
            letras.setdefault(numero, dicc[numero][:2])
        self._diccionario = dicc
        self._letras = letras
        self._indice_semantico = None

    def _ruta_absoluta(self, ruta: str) -> str:
        """En la base las rutas son relativas a la carpeta datos/ (videos_lsb/letras/A.png)."""
        p = Path(ruta)
        return str(p if p.is_absolute() else self.carpeta_videos.parent / p)

    # ------------------------------------------------------------ Sentence-BERT
    def _modelo(self):
        if not self._usar_sbert:
            return None
        if self._sbert is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._sbert = SentenceTransformer(MODELO_SBERT)
            except Exception:
                self._usar_sbert = False
                return None
        return self._sbert

    def _embedding(self, texto: str):
        modelo = self._modelo()
        return None if modelo is None else modelo.encode(texto, normalize_embeddings=True)

    def _semantica_local(self, texto: str) -> tuple[str, float] | None:
        modelo = self._modelo()
        if modelo is None or not self._diccionario:
            return None
        if self._indice_semantico is None:
            frases = list(self._diccionario)
            matriz = modelo.encode([f.lower() for f in frases], normalize_embeddings=True)
            self._indice_semantico = (frases, np.asarray(matriz, dtype=np.float32))
        frases, matriz = self._indice_semantico
        sims = matriz @ np.asarray(self._embedding(texto.lower()), dtype=np.float32)
        i = int(np.argmax(sims))
        return frases[i], float(sims[i])

    def _por_significado(self, texto: str, umbral: float) -> Segmento | None:
        if self.dsn:
            emb = self._embedding(texto.lower())
            if emb is not None:
                try:
                    with bd.conectar(self.dsn) as con:
                        filas = bd.buscar_por_embedding(con, emb)
                    if filas and filas[0][3] >= umbral:
                        id_sena, glosa, ruta, sim = filas[0]
                        return Segmento(normalizar_glosa(glosa), self._ruta_absoluta(ruta), id_sena, float(sim), texto)
                    if filas:
                        return None
                    # sin embeddings en la base: se sigue con la búsqueda local
                except Exception as e:
                    print(f"Aviso: búsqueda semántica en la base de datos no disponible ({e}).")
        r = self._semantica_local(texto)
        if r and r[1] >= umbral:
            id_sena, ruta, glosa = self._diccionario[r[0]]
            return Segmento(glosa, ruta, id_sena, r[1], texto)
        return None

    # ------------------------------------------------------------------ consulta
    def vocabulario(self) -> list[str]:
        """Glosas de palabras con video (sin las letras del alfabeto)."""
        return sorted({glosa for _i, _r, glosa in self._diccionario.values()})

    def letras_disponibles(self) -> list[str]:
        return sorted(self._letras)

    def _exacta(self, tokens: list[str], i: int) -> tuple[int, Segmento] | None:
        """Glosa o sinónimo más largo que empieza en tokens[i]."""
        for n in range(min(MAX_PALABRAS_GLOSA, len(tokens) - i), 0, -1):
            trozo = tokens[i:i + n]
            candidatas = [" ".join(trozo)]
            if n == 1:
                candidatas = variantes(trozo[0])
            else:
                candidatas += [" ".join(trozo[:-1] + [v]) for v in variantes(trozo[-1])[1:]]
            for c in candidatas:
                if c in self._diccionario:
                    id_sena, ruta, glosa = self._diccionario[c]
                    return n, Segmento(glosa, ruta, id_sena, 1.0, " ".join(trozo))
        return None

    def traducir(self, texto: str) -> list[Segmento]:
        tokens = palabras(texto)
        if not tokens:
            return []
        # 1) coincidencias exactas; lo que no coincide queda en tramos
        partes: list[Segmento | list[str]] = []
        i = 0
        while i < len(tokens):
            r = self._exacta(tokens, i)
            if r:
                partes.append(r[1])
                i += r[0]
            else:
                if partes and isinstance(partes[-1], list):
                    partes[-1].append(tokens[i])
                else:
                    partes.append([tokens[i]])
                i += 1
        # 2) significado y 3) deletreo para los tramos sin seña
        segmentos: list[Segmento] = []
        for parte in partes:
            if isinstance(parte, Segmento):
                segmentos.append(parte)
                continue
            if len(parte) > 1:
                s = self._por_significado(" ".join(parte), UMBRAL_SIMILITUD)
                if s:
                    segmentos.append(s)
                    continue
            for palabra in parte:
                s = None if palabra.isdigit() else self._por_significado(palabra, UMBRAL_PALABRA)
                if s:
                    segmentos.append(s)
                else:
                    segmentos.extend(self._deletreo(palabra))
        return segmentos

    def _deletreo(self, palabra: str) -> list[Segmento]:
        res = []
        for letra in self._deletrear(palabra):
            if letra in self._letras:
                id_sena, ruta = self._letras[letra]
                res.append(Segmento(letra, ruta, id_sena, None, palabra))
        return res

    @staticmethod
    def _deletrear(palabra: str) -> list[str]:
        """Separa en letras de la LSB, respetando CH, LL y RR y los números 1 a 10."""
        if palabra.isdigit():
            return [palabra] if 1 <= int(palabra) <= 10 else list(palabra)
        return re.findall(r"CH|LL|RR|.", palabra)
