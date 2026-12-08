"""Convierte los videos de señas CON MOVIMIENTO en secuencias para la GRU (versión provisional).

    python scripts\\segmentar_dinamicas.py --origen "E:\\fotos LSB"

Situación actual: hay UN video por seña (J tiene dos), de UNA sola persona, y en
cada video la seña se repite varias veces. El script:

1. Extrae los landmarks de cada fotograma con MediaPipe (modo video).
   Corrige los fotogramas en que MediaPipe confunde la mano (izquierda/derecha)
   y rellena huecos cortos sin mano.
2. Detecta cada REPETICIÓN de la seña a partir de la energía de movimiento
   (muñeca + forma de la mano): un pico por repetición, cortes en los valles.
3. Reparte las repeticiones EN ORDEN: las primeras ~60 % a entrenamiento, las
   siguientes ~20 % a validación y las últimas ~20 % a prueba. Como todo es de
   una persona, NO es posible separar por personas: la exactitud resultante es
   solo una demostración y NO sirve para evaluar RNF-03.
4. De cada repetición toma ventanas de 30 fotogramas SEGUIDOS (lo mismo que ve
   la app en vivo, 1 s a 30 fps), desplazadas unos fotogramas entre sí
   (aumento temporal). Ninguna ventana mezcla repeticiones de conjuntos distintos.
5. Crea la clase auxiliar «_nada» (mano que se mueve sin hacer una seña
   dinámica) a partir de los landmarks de las señas estáticas de cada persona:
   transiciones entre dos letras y desplazamientos de la mano. Así la GRU no
   «inventa» una J o una Z cada vez que la mano se mueve.

Salida (solo landmarks, nunca video del dataset):
    datos/landmarks/dinamicas/<SEÑA>/V01.npy, V01-val.npy, V01-pru.npy
    datos/landmarks/dinamicas/_nada/<P..>.npy
    datos/landmarks/repeticiones.csv   (seña, video, repetición, fotogramas, conjunto)
    datos/repeticiones/<SEÑA>/...mp4   (clips cortos de cada repetición, para revisarlas;
                                        se omiten con --sin-clips)

Cuando haya más personas: en la app, Entrenar → Señas con movimiento, 6
secuencias por persona y al menos 5 personas; luego reentrenar con
``scripts\\entrenar.py --tipo dinamicas`` (partición por personas).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

from sibi.modelo import dataset as ds  # noqa: E402
from sibi.modelo.landmarks import LARGO_SECUENCIA, N_PUNTOS, N_VALORES, normalizar  # noqa: E402

PERSONA = "V01"  # persona anónima de los videos (distinta de P01..P14 de las fotos)
SUFIJO = {"entrenamiento": "-ent", "validacion": "-val", "prueba": "-pru"}
PASO = {"entrenamiento": 2, "validacion": 3, "prueba": 3}
NADA = "_nada"
NADA_POR_PERSONA = 8
# Letras estáticas que, al moverse, SON una seña dinámica (Ñ = N con vaivén, J = I con curva,
# LL = L con movimiento): en «_nada» no se usan quietas-desplazándose, solo en transiciones.
BASE_DINAMICA = {"N", "I", "L"}


# --------------------------------------------------------------------- extracción
def extraer(video: Path, cache: Path) -> np.ndarray:
    """Landmarks crudos por fotograma (T, 63), con la lateralidad corregida."""
    import cv2

    from sibi.modelo.landmarks import ExtractorLandmarks

    if cache.exists():
        return np.load(cache)["valores"]
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    valores, manos = [], []
    with ExtractorLandmarks("video") as ex:
        i = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            esc = 960 / max(f.shape[:2])
            if esc < 1:
                f = cv2.resize(f, None, fx=esc, fy=esc, interpolation=cv2.INTER_AREA)
            r = ex.procesar(f, int(i * 1000 / fps))
            valores.append(r.valores if r else np.zeros(N_VALORES, np.float32))
            manos.append(r.mano if r else "")
            i += 1
    cap.release()
    v = np.array(valores, np.float32)
    # MediaPipe a veces etiqueta mal la mano y el extractor espeja esos fotogramas:
    # se dejan todos como la mano mayoritaria del video.
    nombres = [m for m in manos if m]
    if nombres:
        mayoria = max(set(nombres), key=nombres.count)
        for i, m in enumerate(manos):
            if m and m != mayoria:
                p = v[i].reshape(N_PUNTOS, 3)
                p[:, 0] = 1.0 - p[:, 0]
    v = _rellenar_huecos(v)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, valores=v, fps=fps)
    return v


def _rellenar_huecos(v: np.ndarray, maximo: int = 6) -> np.ndarray:
    """Interpola linealmente huecos sin mano de hasta ``maximo`` fotogramas."""
    con = np.any(v, axis=1)
    i = 0
    while i < len(v):
        if con[i]:
            i += 1
            continue
        j = i
        while j < len(v) and not con[j]:
            j += 1
        if 0 < i and j < len(v) and j - i <= maximo:
            for k in range(i, j):
                a = (k - i + 1) / (j - i + 1)
                v[k] = (1 - a) * v[i - 1] + a * v[j]
        i = j
    return v


# --------------------------------------------------------------------- segmentación
def _suavizar(x: np.ndarray, n: int) -> np.ndarray:
    return np.convolve(x, np.ones(n) / n, mode="same")


def energia(v: np.ndarray) -> np.ndarray:
    """Movimiento por fotograma: velocidad de la muñeca + cambio de forma de la mano."""
    con = np.any(v, axis=1)
    p = v.reshape(-1, N_PUNTOS, 3)
    forma = normalizar(v).reshape(-1, N_PUNTOS, 3)
    vel_m = np.r_[0, np.linalg.norm(np.diff(p[:, 0, :2], axis=0), axis=1)]
    vel_f = np.r_[0, np.linalg.norm(np.diff(forma, axis=0), axis=(1, 2)) / N_PUNTOS]
    e = vel_m / (np.median(vel_m[con]) + 1e-6) + vel_f / (np.median(vel_f[con]) + 1e-6)
    e[~con] = 0
    e = np.minimum(e, np.percentile(e, 98))  # recorta picos sueltos (saltos de detección)
    return _suavizar(e, 7)


def periodo(e: np.ndarray, minimo: int = 20, maximo: int = 120) -> int:
    s = e - e.mean()
    ac = np.correlate(s, s, "full")[len(s) - 1:]
    ac = ac / (ac[0] + 1e-9)
    maximo = min(maximo, len(ac) - 1)
    return minimo + int(np.argmax(ac[minimo:maximo]))


def picos(e: np.ndarray, distancia: int) -> list[int]:
    """Máximos locales separados al menos ``distancia`` fotogramas (de mayor a menor altura)."""
    umbral = np.percentile(e, 30) + 0.25 * (np.percentile(e, 95) - np.percentile(e, 30))
    cand = [i for i in range(1, len(e) - 1) if e[i] >= e[i - 1] and e[i] >= e[i + 1] and e[i] > umbral]
    elegidos: list[int] = []
    for i in sorted(cand, key=lambda k: -e[k]):
        if all(abs(i - j) >= distancia for j in elegidos):
            elegidos.append(i)
    return sorted(elegidos)


def repeticiones(v: np.ndarray) -> list[tuple[int, int, int]]:
    """Lista de (inicio, pico, fin) de cada repetición."""
    e = energia(v)
    per = periodo(e)
    ps = picos(e, max(12, int(0.6 * per)))
    reps = []
    for k, p in enumerate(ps):
        izq = ps[k - 1] if k else max(0, p - per // 2)
        der = ps[k + 1] if k + 1 < len(ps) else min(len(e) - 1, p + per // 2)
        ini = izq + int(np.argmin(e[izq:p + 1])) if k else izq
        fin = p + int(np.argmin(e[p:der + 1])) if k + 1 < len(ps) else der
        reps.append((ini, p, fin))
    # los cortes entre repeticiones vecinas coinciden: se usa el mismo valle
    for k in range(1, len(reps)):
        valle = reps[k - 1][1] + int(np.argmin(e[reps[k - 1][1]:reps[k][1] + 1]))
        reps[k - 1] = (reps[k - 1][0], reps[k - 1][1], valle)
        reps[k] = (valle, reps[k][1], reps[k][2])
    return reps


def repartir(n: int) -> list[str]:
    """Conjunto de cada repetición, en bloques de repeticiones seguidas:
    ~40 % entrenamiento | ~20 % validación | ~20 % prueba | resto entrenamiento.

    Los bloques son contiguos para que las ventanas de 30 fotogramas no mezclen
    conjuntos, y prueba queda en medio del video (no solo al final, cuando la
    persona ya cambió de postura o está cansada)."""
    if n < 3:
        return ["entrenamiento"] * n
    n_val = n_pru = max(1, round(0.2 * n))
    n_ini = max(1, round(0.4 * n)) if n - n_val - n_pru >= 2 else n - n_val - n_pru
    n_fin = n - n_ini - n_val - n_pru
    return (["entrenamiento"] * n_ini + ["validacion"] * n_val + ["prueba"] * n_pru
            + ["entrenamiento"] * n_fin)


def ventanas(v: np.ndarray, ini: int, pico: int, fin: int, lim_ini: int, lim_fin: int, paso: int) -> list[np.ndarray]:
    """Ventanas de 30 fotogramas seguidos cuyo centro cae en la repetición, dentro de [lim_ini, lim_fin]."""
    L = LARGO_SECUENCIA
    salida = []
    if lim_fin - lim_ini + 1 < L:
        return salida
    centros = range(ini, fin + 1, paso) if fin > ini else [pico]
    for c in centros:
        s = min(max(c - L // 2, lim_ini), lim_fin - L + 1)
        w = v[s:s + L]
        if len(w) == L and np.any(w, axis=1).sum() >= L * 0.8:
            salida.append(w)
    # sin duplicados (al acotar a los límites varias ventanas pueden coincidir)
    unicas, vistos = [], set()
    for w in salida:
        clave = w.tobytes()
        if clave not in vistos:
            vistos.add(clave)
            unicas.append(w)
    return unicas


# --------------------------------------------------------------------- clase «_nada»
def secuencias_nada(estaticas: Path, persona: str, n: int, rng: np.random.Generator) -> np.ndarray:
    """Mano que se mueve sin hacer una seña dinámica: transición entre dos letras + desplazamiento."""
    muestras, letras = [], []
    for d in sorted(estaticas.iterdir()) if estaticas.exists() else []:
        f = d / f"{persona}.npy"
        if f.exists():
            x = np.load(f)
            if len(x):
                muestras.append(x)
                letras.append(d.name)
    if len(muestras) < 2:
        return np.zeros((0, LARGO_SECUENCIA, N_VALORES), np.float32)
    L = LARGO_SECUENCIA
    t = np.linspace(0, 1, L)
    salida = []
    for _ in range(n):
        a, b = rng.choice(len(muestras), 2, replace=rng.random() < 0.3)
        if a == b and letras[a] in BASE_DINAMICA:
            b = (a + 1 + rng.integers(len(muestras) - 1)) % len(muestras)  # N que se mueve ya es Ñ, I es J...
        s1 = muestras[a][rng.integers(len(muestras[a]))].reshape(N_PUNTOS, 3)
        s2 = muestras[b][rng.integers(len(muestras[b]))].reshape(N_PUNTOS, 3)
        tam = rng.uniform(0.12, 0.3)
        r1 = (s1 - s1[:1]) / max(np.linalg.norm(s1 - s1[:1], axis=1).max(), 1e-6) * tam
        r2 = (s2 - s2[:1]) / max(np.linalg.norm(s2 - s2[:1], axis=1).max(), 1e-6) * tam
        t0, dur = rng.uniform(0, 0.6), rng.uniform(0.15, 0.5)
        mezcla = np.clip((t - t0) / dur, 0, 1)
        mezcla = mezcla * mezcla * (3 - 2 * mezcla)  # transición suave
        ang = rng.uniform(0, 2 * np.pi)
        recorrido = rng.uniform(0.0, 1.2) * tam
        # recorrido recto (sin vaivén ni curva: eso es justo lo que distingue a Ñ, J o Z)
        onda = rng.normal(0, 0.01 * tam, size=L)[:, None]
        centro = np.array([rng.uniform(0.3, 0.7), rng.uniform(0.3, 0.7)])
        sec = np.zeros((L, N_PUNTOS, 3), np.float32)
        for k in range(L):
            forma = (1 - mezcla[k]) * r1 + mezcla[k] * r2
            desp = recorrido * (t[k] - 0.5) * np.array([np.cos(ang), np.sin(ang)]) + onda[k]
            sec[k] = forma
            sec[k, :, :2] += centro + desp
            sec[k] += rng.normal(0, 0.002, size=(N_PUNTOS, 3))
        salida.append(sec.reshape(L, N_VALORES))
    return np.array(salida, np.float32)


# --------------------------------------------------------------------- clips para revisar
def guardar_clip(video: Path, ini: int, fin: int, destino: Path) -> None:
    import cv2

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, ini)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.parent / f"_tmp_{abs(hash(destino.name))}.mp4"  # OpenCV no escribe rutas con Ñ
    escritor = None
    for _ in range(fin - ini + 1):
        ok, f = cap.read()
        if not ok:
            break
        esc = 640 / max(f.shape[:2])
        f = cv2.resize(f, None, fx=esc, fy=esc, interpolation=cv2.INTER_AREA)
        if escritor is None:
            escritor = cv2.VideoWriter(str(temporal), cv2.VideoWriter_fourcc(*"mp4v"), fps, (f.shape[1], f.shape[0]))
        escritor.write(f)
    cap.release()
    if escritor is not None:
        escritor.release()
        temporal.replace(destino)


def _quitar_registro_videos(ruta: Path) -> None:
    if not ruta.exists():
        return
    with open(ruta, encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if r.get("origen") != "video"]
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ds.COLUMNAS_REGISTRO)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in ds.COLUMNAS_REGISTRO} for r in filas)


# --------------------------------------------------------------------- principal
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--origen", type=Path, required=True, help="Carpeta del dataset (una carpeta por seña)")
    p.add_argument("--landmarks", type=Path, default=RAIZ_REPO / "datos" / "landmarks")
    p.add_argument("--sin-clips", action="store_true", help="No guardar los clips de cada repetición")
    p.add_argument("--sin-nada", action="store_true", help="No crear la clase auxiliar «_nada»")
    a = p.parse_args(argv)

    base = a.landmarks / "dinamicas"
    cache = a.landmarks.parent / "cache_videos"
    clips = a.landmarks.parent / "repeticiones"
    rng = np.random.default_rng(42)
    filas_csv, registro = [], []
    resumen = []

    carpetas = sorted(d for d in a.origen.iterdir() if d.is_dir() and ds.es_nombre_sena(d.name))
    for carpeta in carpetas:
        videos = sorted(x for x in carpeta.iterdir() if x.is_file() and x.suffix.lower() in ds.EXT_VIDEO)
        if not videos:
            continue
        sena = ds.normalizar_sena(carpeta.name)
        print(f"{sena}: {len(videos)} video(s)", flush=True)
        todas = []  # (video, v, ini, pico, fin)
        for video in videos:
            v = extraer(video, cache / sena / f"{video.stem}.npz")
            for ini, pico, fin in repeticiones(v):
                todas.append((video, v, ini, pico, fin))
        conjuntos = repartir(len(todas))
        # límites: el tramo de repeticiones SEGUIDAS del mismo conjunto y del mismo video al que
        # pertenece cada repetición. Una ventana nunca toma fotogramas de otro conjunto.
        limites: list[tuple[int, int]] = []
        for k, ((video, _v, ini, _p, fin), c) in enumerate(zip(todas, conjuntos)):
            lo, hi = ini, fin
            j = k - 1
            while j >= 0 and conjuntos[j] == c and todas[j][0] == video:
                lo = todas[j][2]
                j -= 1
            j = k + 1
            while j < len(todas) and conjuntos[j] == c and todas[j][0] == video:
                hi = todas[j][4]
                j += 1
            # el valle compartido con la repetición vecina de otro conjunto queda fuera
            if k > 0 and todas[k - 1][0] == video and conjuntos[k - 1] != c and lo == ini:
                lo = ini + 1
            limites.append((lo, hi))
        por_conjunto: dict[str, list[np.ndarray]] = {c: [] for c in SUFIJO}
        n_rep = {c: 0 for c in SUFIJO}
        for n, ((video, v, ini, pico, fin), c) in enumerate(zip(todas, conjuntos), start=1):
            lo, hi = limites[n - 1]
            ws = ventanas(v, ini, pico, fin, lo, hi, PASO[c])
            por_conjunto[c].extend(ws)
            n_rep[c] += 1
            filas_csv.append({"sena": sena, "video": video.name, "repeticion": n, "inicio": ini, "pico": pico,
                              "fin": fin, "segundos": round((fin - ini) / 30, 2), "conjunto": c, "ventanas": len(ws)})
            if not a.sin_clips:
                guardar_clip(video, ini, fin, clips / sena / f"{sena}_rep{n:02d}_{c[:3]}.mp4")
        (base / sena).mkdir(parents=True, exist_ok=True)
        for c, ws in por_conjunto.items():
            archivo = base / sena / f"{PERSONA}{SUFIJO[c]}.npy"
            if not ws:
                archivo.unlink(missing_ok=True)
                continue
            np.save(archivo, np.array(ws, np.float32))
            registro.append({"origen": "video", "usuario": "", "tipo": "dinamicas", "glosa": sena,
                             "participante": f"{PERSONA}{SUFIJO[c]}",
                             "ruta_npy": f"dinamicas/{sena}/{archivo.name}", "fila_inicio": 0, "fila_fin": len(ws)})
        resumen.append((sena, len(todas), n_rep, {c: len(w) for c, w in por_conjunto.items()}))

    if not a.sin_nada:
        destino = base / NADA
        destino.mkdir(parents=True, exist_ok=True)
        personas = sorted({f.stem for f in (a.landmarks / "estaticas").rglob("P*.npy")})
        total = 0
        for persona in personas:
            x = secuencias_nada(a.landmarks / "estaticas", persona, NADA_POR_PERSONA, rng)
            if len(x):
                np.save(destino / f"{persona}.npy", x)
                total += len(x)
        print(f"{NADA}: {total} secuencias de movimiento sin seña ({len(personas)} personas)")

    with open(a.landmarks / "repeticiones.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas_csv[0]) if filas_csv else ["sena"])
        w.writeheader()
        w.writerows(filas_csv)
    if registro:
        _quitar_registro_videos(a.landmarks / "muestras.csv")  # al repetir el script no se duplican filas
        ds.registrar_muestras(a.landmarks, registro)

    print(f"\n{'Seña':<6}{'Repet.':>7}  {'ent/val/pru (repeticiones)':<28}{'ventanas ent/val/pru'}")
    for sena, n, reps, vent in resumen:
        print(f"{sena:<6}{n:>7}  {reps['entrenamiento']:>3}/{reps['validacion']}/{reps['prueba']:<22}"
              f"{vent['entrenamiento']:>4}/{vent['validacion']}/{vent['prueba']}")
    print(f"\nDetalle por repetición: {a.landmarks / 'repeticiones.csv'}")
    if not a.sin_clips:
        print(f"Clips para revisar el corte: {clips}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
