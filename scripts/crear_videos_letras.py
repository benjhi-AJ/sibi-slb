"""Crea las imágenes y videos del alfabeto y los números para deletrear (texto -> LSB).

Usa lo que ya hay en el dataset, sin subir nada a internet:

* Letras con FOTOS (A, B, C...): entre las fotos de TODOS los estudiantes
  elige la que el modelo entrenado reconoce con más seguridad (confianza de
  MediaPipe x probabilidad del MLP para esa letra), recorta la zona de la mano
  (así no sale la cara) y la guarda como imagen WebP de 480 x 480 (20-40 KB, misma calidad que PNG). Una seña
  estática no necesita video: la app muestra la imagen 1,2 s.
* Señas con VIDEO suelto en su carpeta (J, Z, CH, LL, Ñ, 10...): usa ese video,
  porque llevan movimiento. También lo recorta a la zona de la mano y, si es
  largo, se queda con los 2,5 s de más movimiento. Se guarda en MP4.
* Carpetas con fotos sueltas sin subcarpetas de estudiante (los números 1 a 9):
  toma la primera foto donde se detecta la mano.

Los archivos quedan en datos/videos_lsb/letras, se registran en
datos/videos_lsb/indice.csv y la foto elegida para cada letra se anota en
datos/videos_lsb/elegidas.csv (letra, estudiante, foto, confianza, probabilidad). La app los usa para deletrear cualquier palabra
que todavía no tenga video propio.

Ejemplo (Windows, con el entorno activado):

    python scripts\\crear_videos_letras.py --origen "E:\\fotos LSB"
    python scripts\\crear_videos_letras.py --origen "E:\\fotos LSB" --estudiante 3

Sin ``--estudiante`` se revisan ``--fotos-por-estudiante`` fotos de cada
estudiante (8 por defecto, repartidas) y se queda la mejor. Con
``--estudiante N`` se usan solo las fotos de la subcarpeta N (1 = la primera,
como en el Explorador), por ejemplo si solo un estudiante firmó el permiso
para mostrar su mano. ``--excluir Alm3,Alm7`` deja fuera a esos estudiantes.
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
SEGUNDOS_RECORTE = 2.5  # videos largos (repiten la seña): se deja el tramo de más movimiento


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


def guardar_imagen(img, destino: Path) -> None:
    """WebP calidad 90: mucho más liviano que PNG, sin diferencia visible."""
    import cv2

    ok, datos = cv2.imencode(".webp", img, [cv2.IMWRITE_WEBP_QUALITY, 90])
    if not ok:
        raise RuntimeError("No se pudo codificar la imagen WebP.")
    datos.tofile(str(destino))


def caja_mano(puntos_por_cuadro: list, ancho: int, alto: int, margen: float = 0.6):
    """Cuadrado que contiene la mano en todos los cuadros del video (x0, y0, lado) o None."""
    validos = [p for p in puntos_por_cuadro if p is not None]
    if not validos:
        return None
    todos = np.concatenate(validos)
    xs, ys = todos[:, 0] * ancho, todos[:, 1] * alto
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    lado = int(min(max(max(xs.max() - xs.min(), ys.max() - ys.min()) * (1 + 2 * margen), 160), max(ancho, alto)))
    lado = min(lado, ancho, alto)
    x0 = int(np.clip(cx - lado / 2, 0, ancho - lado))
    y0 = int(np.clip(cy - lado / 2, 0, alto - lado))
    return x0, y0, lado


def tramo_con_mas_movimiento(puntos_por_cuadro: list, fps: float) -> tuple[int, int]:
    n = len(puntos_por_cuadro)
    largo = int(round(SEGUNDOS_RECORTE * fps))
    if n <= largo * 1.6:
        return 0, n
    mov = np.zeros(n)
    for i in range(1, n):
        a, b = puntos_por_cuadro[i - 1], puntos_por_cuadro[i]
        if a is not None and b is not None:
            mov[i] = float(np.abs(a - b).sum())
    acumulado = np.convolve(mov, np.ones(largo), mode="valid")
    inicio = int(np.argmax(acumulado))
    return inicio, inicio + largo


def clip_de_video(extractor_video, origen: Path, destino: Path) -> int:
    """Lee el video (copiado a una ruta sin tildes), lo recorta a la mano y lo guarda en MP4."""
    import cv2

    temporal = ruta_temporal_ascii(origen.suffix.lower())
    shutil.copyfile(origen, temporal)
    cap = cv2.VideoCapture(str(temporal))
    fps = cap.get(cv2.CAP_PROP_FPS) or FPS
    cuadros, puntos = [], []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        lado = max(frame.shape[:2])
        if lado > 1280:
            f = 1280 / lado
            frame = cv2.resize(frame, (int(frame.shape[1] * f), int(frame.shape[0] * f)), interpolation=cv2.INTER_AREA)
        r = extractor_video.procesar(frame, int(len(cuadros) * 1000 / fps))
        cuadros.append(frame)
        puntos.append(extractor_video.ultimos_puntos.copy() if r is not None else None)
    cap.release()
    temporal.unlink(missing_ok=True)
    if not cuadros:
        return 0
    a, b = tramo_con_mas_movimiento(puntos, fps)
    cuadros, puntos = cuadros[a:b], puntos[a:b]
    alto, ancho = cuadros[0].shape[:2]
    caja = caja_mano(puntos, ancho, alto)
    if caja:
        x0, y0, lado = caja
        salida = [cv2.resize(c[y0:y0 + lado, x0:x0 + lado], (LADO, LADO), interpolation=cv2.INTER_AREA) for c in cuadros]
    else:
        salida = [ajustar_cuadro(c) for c in cuadros]
    escritor = cv2.VideoWriter(str(destino), cv2.VideoWriter_fourcc(*"mp4v"), fps, (LADO, LADO))
    for c in salida:
        escritor.write(c)
    escritor.release()
    return len(salida)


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
    p.add_argument("--excluir", default="", help="Estudiantes que no deben aparecer, p. ej. Alm3,Alm7")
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
    elegidas: list[list] = []
    with ExtractorLandmarks("imagen") as extractor:
        for carpeta in carpetas:
            sena = ds.normalizar_sena(carpeta.name)
            existente = videoteca.buscar(sena)
            sueltos = sorted((f for f in carpeta.iterdir() if f.is_file()), key=lambda f: ds.orden_natural(f.name))
            videos = [f for f in sueltos if f.suffix.lower() in ds.EXT_VIDEO]
            subcarpetas = sorted((d for d in carpeta.iterdir() if d.is_dir()), key=lambda d: ds.orden_natural(d.name))
            if not videos:  # también videos dentro de las subcarpetas de estudiantes
                videos = [f for d in subcarpetas for f in sorted(d.iterdir()) if f.suffix.lower() in ds.EXT_VIDEO]
            formato_ok = existente and (existente.ruta.suffix.lower() == ".webp") != bool(videos)
            if existente and existente.es_letra and formato_ok and not args.sobrescribir:
                print(f"  {sena:>3}: ya existe ({existente.ruta.name})")
                hechas.append(sena)
                continue
            temporal = ruta_temporal_ascii(".mp4")
            try:
                if videos:
                    with ExtractorLandmarks("video") as extractor_video:
                        n = clip_de_video(extractor_video, videos[0], temporal)
                    if n:
                        videoteca.agregar(sena, temporal, origen="letra", mover=True)
                        print(f"  {sena:>3}: video «{videos[0].name}» recortado a la mano ({n} cuadros)")
                        elegidas.append([sena, "video", videos[0].name, "", ""])
                        hechas.append(sena)
                        continue
                temporal.unlink(missing_ok=True)
                temporal = temporal.with_suffix(".webp")
                grupos = [(d.name, sorted((f for f in d.iterdir() if f.suffix.lower() in ds.EXT_IMAGEN),
                                                     key=lambda f: ds.orden_natural(f.name)))
                          for i, d in enumerate(subcarpetas, start=1)]
                if args.estudiante:
                    grupos = grupos[args.estudiante - 1:args.estudiante]
                excluir = {x.strip().lower() for x in args.excluir.split(",") if x.strip()}
                grupos = [g for g in grupos if g[0].lower() not in excluir]
                grupos.append(("fotos sueltas", [f for f in sueltos if f.suffix.lower() in ds.EXT_IMAGEN]))
                elegido = mejor_foto(extractor, clasificador, sena, grupos, args.fotos_por_estudiante)
                if not elegido:
                    faltan.append(sena)
                    print(f"  {sena:>3}: SIN CLIP (no hay video ni foto con la mano detectada)")
                    continue
                img = leer_imagen(elegido["ruta"])
                guardar_imagen(recortar_mano(img, elegido["puntos"]), temporal)
                videoteca.agregar(sena, temporal, origen="letra", mover=True)
                elegidas.append([sena, elegido["quien"], elegido["ruta"].name, f"{elegido['confianza']:.3f}",
                                 "" if elegido["prob"] is None else f"{elegido['prob']:.4f}"])
                detalle = f"confianza mano {elegido['confianza']:.2f}"
                if elegido["prob"] is not None:
                    detalle += f", modelo {elegido['prob']:.0%}"
                print(f"  {sena:>3}: foto «{elegido['ruta'].name}» de {elegido['quien']} "
                      f"({detalle}; {elegido['revisadas']} fotos revisadas)")
                hechas.append(sena)
            finally:
                temporal.unlink(missing_ok=True)

    if elegidas:
        import csv

        anteriores = {}
        archivo = args.destino / "elegidas.csv"
        if archivo.exists():
            with archivo.open(encoding="utf-8-sig", newline="") as f:
                anteriores = {fila[0]: fila for fila in list(csv.reader(f, delimiter=";"))[1:] if fila}
        anteriores.update({fila[0]: fila for fila in elegidas})
        with archivo.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["letra", "estudiante", "archivo", "confianza_mano", "probabilidad_modelo"])
            w.writerows(sorted(anteriores.values(), key=lambda fila: ds.orden_natural(fila[0])))
    print(f"\nListo: {len(hechas)} letras y números en {args.destino / 'letras'}")
    alfabeto = "A B C CH D E F G H I J K L LL M N Ñ O P Q R RR S T U V W X Y Z 1 2 3 4 5 6 7 8 9 10".split()
    sin_nada = [s for s in alfabeto if s not in hechas and s not in faltan]
    if faltan or sin_nada:
        print("Sin clip todavía:", ", ".join(faltan + sin_nada))
        print("Esas letras se saltan al deletrear hasta que tengan foto o video.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
