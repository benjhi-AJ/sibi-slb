"""Crea los videos del alfabeto y los números para deletrear (Pipeline B, texto -> LSB).

Usa lo que ya hay en el dataset, sin subir nada a internet:

* Letras con FOTOS (A, B, C...): entre las fotos de TODOS los estudiantes
  elige la que el modelo entrenado reconoce con más seguridad (confianza de
  MediaPipe x probabilidad del MLP para esa letra), recorta la zona de la mano
  (así no sale la cara) y la convierte en un clip de 1 s.
* Señas con VIDEO suelto en su carpeta (J, Z, CH, LL, Ñ, 10...): usa ese video,
  porque llevan movimiento.
* Carpetas con fotos sueltas sin subcarpetas de estudiante (los números 1 a 9):
  toma la primera foto donde se detecta la mano.

Los clips quedan en datos/videos_lsb/letras y se registran en
datos/videos_lsb/indice.csv. La app los usa para deletrear cualquier palabra
que todavía no tenga video propio.

Ejemplo (Windows, con el entorno activado):

    python scripts\\crear_videos_letras.py --origen "E:\\fotos LSB"
    python scripts\\crear_videos_letras.py --origen "E:\\fotos LSB" --estudiante 3

Sin ``--estudiante`` se revisan ``--fotos-por-estudiante`` fotos de cada
estudiante (8 por defecto, repartidas) y se queda la mejor. Con
``--estudiante N`` se usan solo las fotos de la subcarpeta N (1 = la primera,
como en el Explorador), por ejemplo si solo un estudiante firmó el permiso
para mostrar su mano.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

import numpy as np  # noqa: E402

from sibi.modelo import dataset as ds  # noqa: E402
from sibi.modelo.videoteca import Videoteca, ruta_temporal_ascii  # noqa: E402

LADO = 480  # clips cuadrados de 480 x 480
FPS = 30
SEGUNDOS_FOTO = 1.0


def leer_imagen(ruta: Path):
    import cv2

    datos = np.fromfile(str(ruta), dtype=np.uint8)  # admite tildes y Ñ en la ruta
    img = cv2.imdecode(datos, cv2.IMREAD_COLOR)
    if img is None:
        return None
    lado = max(img.shape[:2])
    if lado > 1280:
        f = 1280 / lado
        img = cv2.resize(img, (int(img.shape[1] * f), int(img.shape[0] * f)), interpolation=cv2.INTER_AREA)
    return img


def recortar_mano(img, puntos: np.ndarray, margen: float = 0.9):
    """Recorte cuadrado alrededor de la mano (puntos x, y normalizados de MediaPipe)."""
    import cv2

    alto, ancho = img.shape[:2]
    xs, ys = puntos[:, 0] * ancho, puntos[:, 1] * alto
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    lado = max(xs.max() - xs.min(), ys.max() - ys.min()) * (1 + 2 * margen)
    lado = int(min(max(lado, 120), max(alto, ancho)))
    x0 = int(np.clip(cx - lado / 2, 0, max(0, ancho - lado)))
    y0 = int(np.clip(cy - lado / 2, 0, max(0, alto - lado)))
    recorte = img[y0:y0 + lado, x0:x0 + lado]
    return cv2.resize(recorte, (LADO, LADO), interpolation=cv2.INTER_AREA)


def ajustar_cuadro(img):
    """Encaja un fotograma en LADO x LADO sin deformarlo (bandas oscuras si hace falta)."""
    import cv2

    alto, ancho = img.shape[:2]
    f = LADO / max(alto, ancho)
    img = cv2.resize(img, (max(1, int(ancho * f)), max(1, int(alto * f))), interpolation=cv2.INTER_AREA)
    lienzo = np.full((LADO, LADO, 3), 24, np.uint8)
    y, x = (LADO - img.shape[0]) // 2, (LADO - img.shape[1]) // 2
    lienzo[y:y + img.shape[0], x:x + img.shape[1]] = img
    return lienzo


def escribir_clip(cuadros, destino: Path) -> None:
    import cv2

    escritor = cv2.VideoWriter(str(destino), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (LADO, LADO))
    if not escritor.isOpened():
        raise RuntimeError("OpenCV no pudo crear el video (códec mp4v).")
    for c in cuadros:
        escritor.write(c)
    escritor.release()


def clip_de_foto(img, destino: Path) -> None:
    n = int(FPS * SEGUNDOS_FOTO)
    negro = np.zeros_like(img)
    entrada = [(negro * (1 - a) + img * a).astype(np.uint8) for a in np.linspace(0.3, 1, 4)]
    escribir_clip(entrada + [img] * (n - len(entrada)), destino)


def clip_de_video(origen: Path, destino: Path) -> int:
    """Copia el video a una ruta sin tildes, lo lee y lo reescribe en 480 x 480."""
    import cv2

    temporal = ruta_temporal_ascii(origen.suffix.lower())
    shutil.copyfile(origen, temporal)
    cap = cv2.VideoCapture(str(temporal))
    cuadros = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        cuadros.append(ajustar_cuadro(frame))
    cap.release()
    temporal.unlink(missing_ok=True)
    if cuadros:
        escribir_clip(cuadros, destino)
    return len(cuadros)


def repartidas(fotos: list[Path], n: int) -> list[Path]:
    if len(fotos) <= n:
        return fotos
    return [fotos[int(i)] for i in np.linspace(0, len(fotos) - 1, n)]


def mejor_foto(extractor, clasificador, sena: str, grupos: list[tuple[str, list[Path]]], por_grupo: int):
    """Detecta la mano en las fotos candidatas y devuelve la de mayor puntaje.

    Puntaje = confianza de MediaPipe x probabilidad que da el MLP a la letra
    correcta (si hay modelo y conoce la letra); si no, solo la confianza.
    """
    candidatos = []
    for quien, fotos in grupos:
        for ruta in repartidas(fotos, por_grupo):
            img = leer_imagen(ruta)
            if img is None:
                continue
            r = extractor.procesar(img)
            if r is not None:
                candidatos.append((quien, ruta, r.confianza, r.valores, extractor.ultimos_puntos.copy()))
    if not candidatos:
        return None
    conf = np.array([c[2] for c in candidatos], np.float32)
    prob = None
    if clasificador is not None and sena in clasificador.etiquetas:
        prob = clasificador.probabilidad(np.stack([c[3] for c in candidatos]), sena)
    puntaje = conf * prob if prob is not None else conf
    i = int(np.argmax(puntaje))
    quien, ruta, c, _v, puntos = candidatos[i]
    return {"quien": quien, "ruta": ruta, "puntos": puntos, "confianza": float(c),
            "prob": None if prob is None else float(prob[i]), "revisadas": len(candidatos)}


def cargar_clasificador(ruta: Path):
    if not ruta.exists():
        print(f"(No hay modelo en {ruta}: se elige solo por la confianza de MediaPipe.)")
        return None
    try:
        from sibi.modelo.clasificadores import Clasificador

        return Clasificador(ruta)
    except Exception as e:  # sin TensorFlow se sigue igual
        print(f"(No se pudo cargar el modelo: {e}. Se elige solo por la confianza de MediaPipe.)")
        return None


def principal() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--origen", required=True, type=Path, help="Carpeta del dataset (la que tiene A, B, C...)")
    p.add_argument("--destino", type=Path, default=RAIZ_REPO / "datos" / "videos_lsb")
    p.add_argument("--estudiante", type=int, help="Usar solo este estudiante (posición: 1 = primera subcarpeta)")
    p.add_argument("--fotos-por-estudiante", type=int, default=8, help="Fotos que se prueban por estudiante y letra")
    p.add_argument("--modelo", type=Path, default=RAIZ_REPO / "modelos" / "mlp.keras")
    p.add_argument("--sobrescribir", action="store_true", help="Rehace los clips que ya existen")
    args = p.parse_args()

    if not args.origen.is_dir():
        print(f"No existe la carpeta {args.origen}")
        return 1
    from sibi.modelo.landmarks import ExtractorLandmarks

    videoteca = Videoteca(args.destino)
    hechas, faltan = [], []
    carpetas = sorted((d for d in args.origen.iterdir() if d.is_dir() and ds.es_nombre_sena(d.name)),
                      key=lambda d: ds.orden_natural(ds.normalizar_sena(d.name)))
    clasificador = cargar_clasificador(args.modelo)
    with ExtractorLandmarks("imagen") as extractor:
        for carpeta in carpetas:
            sena = ds.normalizar_sena(carpeta.name)
            existente = videoteca.buscar(sena)
            if existente and existente.es_letra and not args.sobrescribir:
                print(f"  {sena:>3}: ya existe ({existente.ruta.name})")
                hechas.append(sena)
                continue
            sueltos = sorted((f for f in carpeta.iterdir() if f.is_file()), key=lambda f: ds.orden_natural(f.name))
            videos = [f for f in sueltos if f.suffix.lower() in ds.EXT_VIDEO]
            subcarpetas = sorted((d for d in carpeta.iterdir() if d.is_dir()), key=lambda d: ds.orden_natural(d.name))
            if not videos:  # también videos dentro de las subcarpetas de estudiantes
                videos = [f for d in subcarpetas for f in sorted(d.iterdir()) if f.suffix.lower() in ds.EXT_VIDEO]
            temporal = ruta_temporal_ascii(".mp4")
            try:
                if videos:
                    n = clip_de_video(videos[0], temporal)
                    if n:
                        videoteca.agregar(sena, temporal, origen="letra", mover=True)
                        print(f"  {sena:>3}: video «{videos[0].name}» ({n} cuadros)")
                        hechas.append(sena)
                        continue
                grupos = [(d.name, sorted((f for f in d.iterdir() if f.suffix.lower() in ds.EXT_IMAGEN),
                                                     key=lambda f: ds.orden_natural(f.name)))
                          for i, d in enumerate(subcarpetas, start=1)]
                if args.estudiante:
                    grupos = grupos[args.estudiante - 1:args.estudiante]
                grupos.append(("fotos sueltas", [f for f in sueltos if f.suffix.lower() in ds.EXT_IMAGEN]))
                elegido = mejor_foto(extractor, clasificador, sena, grupos, args.fotos_por_estudiante)
                if not elegido:
                    faltan.append(sena)
                    print(f"  {sena:>3}: SIN CLIP (no hay video ni foto con la mano detectada)")
                    continue
                img = leer_imagen(elegido["ruta"])
                clip_de_foto(recortar_mano(img, elegido["puntos"]), temporal)
                videoteca.agregar(sena, temporal, origen="letra", mover=True)
                detalle = f"confianza mano {elegido['confianza']:.2f}"
                if elegido["prob"] is not None:
                    detalle += f", modelo {elegido['prob']:.0%}"
                print(f"  {sena:>3}: foto «{elegido['ruta'].name}» de {elegido['quien']} "
                      f"({detalle}; {elegido['revisadas']} fotos revisadas)")
                hechas.append(sena)
            finally:
                temporal.unlink(missing_ok=True)

    print(f"\nListo: {len(hechas)} clips en {args.destino / 'letras'}")
    alfabeto = "A B C CH D E F G H I J K L LL M N Ñ O P Q R RR S T U V W X Y Z 1 2 3 4 5 6 7 8 9 10".split()
    sin_nada = [s for s in alfabeto if s not in hechas and s not in faltan]
    if faltan or sin_nada:
        print("Sin clip todavía:", ", ".join(faltan + sin_nada))
        print("Esas letras se saltan al deletrear hasta que tengan foto o video.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
