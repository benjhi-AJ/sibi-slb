"""Genera el material de dactilología (letras y números) para la traducción texto -> LSB.

Guarda UNA sola muestra por seña en datos/videos_lsb/, recortada a la zona de la mano:

* Letras estáticas (A, B, C...): entre las fotos de TODOS los estudiantes, la que el
  MLP entrenado reconoce con mayor probabilidad como esa letra (con --criterio persona,
  todas de un mismo estudiante). Se guarda como imagen WebP cuadrada (A.webp).
* Números en carpetas sueltas (1 ... 9): la foto con mayor confianza de MediaPipe, en WebP.
* Señas con movimiento (J, Z, CH, LL, Ñ, 10): el tramo del video con más movimiento de la
  mano, recortado a la zona que recorre la mano, como video MP4 (J.mp4).

La app muestra la imagen durante 1,2 s y reproduce los videos. Lo elegido queda anotado
en elegidas.csv (seña, estudiante, archivo de origen, probabilidad del MLP).

Requiere haber corrido antes scripts/extraer_landmarks.py y scripts/entrenar.py.

    .venv\\Scripts\\python scripts\\generar_videos_letras.py --origen "E:\\fotos LSB"
    .venv\\Scripts\\python scripts\\generar_videos_letras.py --origen "E:\\fotos LSB" --excluir Alm3

Las imágenes quedan solo en esta computadora (datos/ no se sube a GitHub).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from sibi.modelo import dataset as ds  # noqa: E402

FPS = 30
LADO = 480  # las imágenes y videos se guardan cuadrados de 480 x 480
MARGEN = 1.6  # el recorte es 1,6 veces el tamaño de la mano, para que no quede pegada al borde
CALIDAD_WEBP = 90


def _leer(ruta: Path):
    return cv2.imdecode(np.fromfile(str(ruta), dtype=np.uint8), cv2.IMREAD_COLOR)


def _caja_mano(extractor, img) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) de la mano en píxeles, o None si no se detecta."""
    alto, ancho = img.shape[:2]
    f = min(1.0, 960 / max(alto, ancho))  # igual que en la extracción: MediaPipe detecta mejor a 960 px
    r = extractor.procesar(cv2.resize(img, (int(ancho * f), int(alto * f)), interpolation=cv2.INTER_AREA))
    if r is None:
        return None
    p = r.valores.reshape(21, 3)
    xs, ys = p[:, 0] * ancho, p[:, 1] * alto
    return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())


def _cuadro(caja, ancho: int, alto: int) -> tuple[int, int, int]:
    """Recorte cuadrado (x, y, lado) centrado en la caja, con margen y dentro de la imagen."""
    x0, y0, x1, y1 = caja
    lado = int(min(max(x1 - x0, y1 - y0) * MARGEN, ancho, alto))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    x = int(min(max(cx - lado / 2, 0), ancho - lado))
    y = int(min(max(cy - lado / 2, 0), alto - lado))
    return x, y, lado


def _recortar(img, cuadro) -> np.ndarray:
    x, y, lado = cuadro
    return cv2.resize(img[y:y + lado, x:x + lado], (LADO, LADO), interpolation=cv2.INTER_AREA)


def _guardar_imagen(destino: Path, img) -> None:
    ok, datos = cv2.imencode(".webp", img, [cv2.IMWRITE_WEBP_QUALITY, CALIDAD_WEBP])
    if not ok:
        raise RuntimeError(f"No se pudo codificar {destino.name}")
    datos.tofile(str(destino))  # tofile admite tildes y Ñ en la ruta


def _guardar_video(destino: Path, fotogramas) -> None:
    # cv2.VideoWriter no acepta tildes ni Ñ en la ruta en Windows: se usa un nombre temporal.
    tmp = destino.with_name("_tmp_video.mp4")
    w = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (LADO, LADO))
    for f in fotogramas:
        w.write(f)
    w.release()
    tmp.replace(destino)


def _elegir_persona(landmarks: Path, mapeo: dict[str, str], preferida: str | None) -> str:
    """Código P.. del estudiante con más letras bien detectadas (o el indicado)."""
    if preferida:
        if preferida not in mapeo:
            raise SystemExit(f"No existe la persona {preferida}. Opciones: {', '.join(sorted(mapeo, key=ds.orden_natural))}")
        return mapeo[preferida]
    puntaje: dict[str, tuple[int, float]] = {}
    for codigo in mapeo.values():
        letras, confs = 0, []
        for csv_ in (landmarks / "estaticas").glob(f"*/{codigo}.csv"):
            with open(csv_, encoding="utf-8") as f:
                c = [float(r["confianza"]) for r in csv.DictReader(f)]
            if len(c) >= 10:
                letras += 1
                confs.append(np.mean(c))
        puntaje[codigo] = (letras, float(np.mean(confs)) if confs else 0.0)
    return max(puntaje, key=lambda k: puntaje[k])


def _mejor_foto(landmarks: Path, sena: str, codigos: list[str], clf) -> tuple[str, str, float | None] | None:
    """(codigo, archivo, probabilidad MLP) de la mejor foto de la seña entre los códigos dados.

    Con el MLP: la foto que el modelo reconoce con MÁS probabilidad como esa seña (la más
    «de libro»); en empate, la de mayor confianza de MediaPipe. Sin MLP: solo MediaPipe.
    """
    from sibi.modelo.landmarks import normalizar

    k = clf.etiquetas.index(sena) if clf is not None and sena in clf.etiquetas else None
    mejor = None
    for codigo in codigos:
        npy = landmarks / "estaticas" / sena / f"{codigo}.npy"
        if not npy.exists():
            continue
        x = np.load(npy)
        if not len(x):
            continue
        with open(npy.with_suffix(".csv"), encoding="utf-8") as f:
            filas = list(csv.DictReader(f))  # mismas filas y en el mismo orden que el .npy
        conf = np.array([float(r["confianza"]) for r in filas])
        if k is not None:
            prob = clf.modelo(normalizar(x), training=False).numpy()[:, k]
            puntaje = prob + 0.001 * conf
        else:
            prob, puntaje = None, conf
        i = int(np.argmax(puntaje))
        if mejor is None or puntaje[i] > mejor[3]:
            mejor = (codigo, filas[i]["archivo"], float(prob[i]) if prob is not None else None, float(puntaje[i]))
    return mejor[:3] if mejor else None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--origen", required=True, type=Path, help="Carpeta del dataset (A ... Z, 1 ... 10)")
    p.add_argument("--landmarks", type=Path, default=RAIZ_REPO / "datos" / "landmarks")
    p.add_argument("--destino", type=Path, default=RAIZ_REPO / "datos" / "videos_lsb")
    p.add_argument("--criterio", default="modelo", choices=["modelo", "persona"],
                   help="modelo (por defecto): la foto que el MLP reconoce con mayor confianza, de cualquier "
                        "estudiante. persona: todas las letras del mismo estudiante.")
    p.add_argument("--persona", default=None, help="Con --criterio persona: carpeta del estudiante (ej. Alm3).")
    p.add_argument("--excluir", default="", help="Estudiantes que no se muestran, separados por coma (ej. Alm3,Alm7)")
    p.add_argument("--segundos-video", type=float, default=2.5, help="Duración de las señas con movimiento")
    a = p.parse_args(argv)

    mapeo_csv = a.landmarks / "personas_mapeo.csv"
    if not mapeo_csv.exists():
        print("Falta datos\\landmarks: ejecute primero scripts\\extraer_landmarks.py")
        return 1
    with open(mapeo_csv, encoding="utf-8") as f:
        mapeo = {r["persona"]: r["codigo"] for r in csv.DictReader(f)}
    excluidos = {x.strip() for x in a.excluir.split(",") if x.strip()}
    mapeo = {n: c for n, c in mapeo.items() if n not in excluidos}
    inverso = {c: n for n, c in mapeo.items()}

    clf = None
    ruta_mlp = RAIZ_REPO / "modelos" / "mlp.keras"
    if a.criterio == "modelo" and ruta_mlp.exists():
        from sibi.modelo.clasificadores import Clasificador

        clf = Clasificador(ruta_mlp)
        codigos = sorted(mapeo.values())
        print("Criterio: para cada letra, la foto que el MLP reconoce con mayor confianza (cualquier estudiante).")
    else:
        codigo = _elegir_persona(a.landmarks, mapeo, a.persona)
        codigos = [codigo] + sorted(c for c in mapeo.values() if c != codigo)
        print(f"Criterio: todas las letras de {inverso[codigo]} (si falta alguna, de otro estudiante).")

    a.destino.mkdir(parents=True, exist_ok=True)
    from sibi.modelo.landmarks import ExtractorLandmarks, asegurar_modelo

    # Sin espejar: se necesitan las coordenadas reales de la mano en la imagen para recortarla.
    extractor = ExtractorLandmarks("imagen", asegurar_modelo(), 0.5, False)
    elegidas = [["sena", "formato", "estudiante", "archivo_origen", "prob_mlp"]]
    hechos, faltan = [], []
    for carpeta in sorted((d for d in a.origen.iterdir() if d.is_dir() and ds.es_nombre_sena(d.name)),
                          key=lambda d: ds.orden_natural(d.name)):
        sena = ds.normalizar_sena(carpeta.name)
        for viejo in a.destino.glob(f"{sena}.*"):  # se reemplaza la versión anterior (mp4 o webp)
            viejo.unlink()
        videos = sorted(x for x in carpeta.rglob("*") if x.suffix.lower() in ds.EXT_VIDEO)
        if videos:
            hechos.append(_video_recortado(videos[0], a.destino / f"{sena}.mp4", extractor, a.segundos_video))
            elegidas.append([sena, "mp4", "", videos[0].name, ""])
            continue
        if any(d.is_dir() for d in carpeta.iterdir()):  # letra estática con subcarpeta por estudiante
            elegido = _mejor_foto(a.landmarks, sena, codigos, clf)
            if elegido is None:
                faltan.append(sena)
                continue
            cod, archivo, prob = elegido
            origen, estudiante = carpeta / inverso[cod] / archivo, inverso[cod]
        else:  # fotos sueltas (números 1 ... 9): la de mayor confianza de MediaPipe
            origen, estudiante, prob, mejor = None, "", None, -1.0
            for foto in sorted(carpeta.iterdir(), key=lambda x: ds.orden_natural(x.name)):
                if foto.suffix.lower() in ds.EXT_IMAGEN:
                    img = _leer(foto)
                    r = extractor.procesar(img) if img is not None else None
                    if r is not None and r.confianza > mejor:
                        origen, mejor = foto, r.confianza
            if origen is None:
                faltan.append(sena)
                continue
        img = _leer(origen)
        caja = _caja_mano(extractor, img)
        if caja is None:
            faltan.append(sena)
            continue
        _guardar_imagen(a.destino / f"{sena}.webp", _recortar(img, _cuadro(caja, img.shape[1], img.shape[0])))
        elegidas.append([sena, "webp", estudiante, origen.name, f"{prob:.4f}" if prob is not None else ""])
        hechos.append(f"{sena} ({estudiante or 'foto'}" + (f", MLP {prob:.0%}" if prob is not None else "") + ")")
    extractor.cerrar()
    with open(a.destino / "elegidas.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(elegidas)
    total = sum(x.stat().st_size for x in a.destino.iterdir() if x.suffix in (".webp", ".mp4"))
    print(f"\n{len(hechos)} señas en {a.destino} ({total / 1e6:.1f} MB):")
    print("  " + ", ".join(hechos))
    if faltan:
        print(f"Sin material (no se detectó la mano): {', '.join(faltan)}")
    return 0


def _video_recortado(ruta: Path, destino: Path, extractor, segundos: float) -> str:
    """Toma la ventana de `segundos` con más movimiento y la recorta a la zona que recorre la mano."""
    cap = cv2.VideoCapture(str(ruta))
    cuadros = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        cuadros.append(f)
    cap.release()
    alto, ancho = cuadros[0].shape[:2]
    cajas = [_caja_mano(extractor, cuadros[i]) for i in range(0, len(cuadros), 3)]
    centros = [None if c is None else np.array([(c[0] + c[2]) / 2 / ancho, (c[1] + c[3]) / 2 / alto]) for c in cajas]
    # Movimiento entre muestras consecutivas (cada 3 fotogramas); los videos repiten la seña varias veces.
    mov = np.array([0.0 if x is None or y is None else float(np.abs(y - x).sum()) for x, y in zip(centros, centros[1:])])
    n = max(1, int(segundos * FPS / 3))
    ini = int(np.convolve(mov, np.ones(n), mode="valid").argmax()) if len(mov) > n else 0
    tramo = cuadros[ini * 3: (ini + n) * 3]
    visibles = [c for c in cajas[ini: ini + n] if c is not None]
    if visibles:
        union = (min(c[0] for c in visibles), min(c[1] for c in visibles),
                 max(c[2] for c in visibles), max(c[3] for c in visibles))
        cuadro = _cuadro(union, ancho, alto)
    else:
        lado = min(ancho, alto)
        cuadro = ((ancho - lado) // 2, (alto - lado) // 2, lado)
    _guardar_video(destino, [_recortar(f, cuadro) for f in tramo])
    return f"{destino.stem} (video {len(tramo) / FPS:.1f} s)"


if __name__ == "__main__":
    sys.exit(main())
