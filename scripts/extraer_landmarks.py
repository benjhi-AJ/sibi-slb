"""Extrae los 21 landmarks de la mano de TODO el dataset crudo (fotos y videos).

Se ejecuta en la computadora donde están las imágenes (los 24 GB nunca se
suben a GitHub ni a la nube). Genera archivos livianos por persona y seña:

    datos/landmarks/estaticas/<SENA>/<P01>.npy   (N, 63)   fotos
    datos/landmarks/estaticas/<SENA>/<P01>.csv   lo mismo, legible en Excel
    datos/landmarks/dinamicas/<SENA>/<P01>.npy   (M, 30, 63) videos
    datos/landmarks/dinamicas/<SENA>/<P01>.csv   resumen por video
    datos/landmarks/indice.csv                   conteo por seña y persona
    datos/landmarks/particion.json               personas de entrenamiento, validación y prueba
    datos/landmarks/personas_mapeo.csv           nombre real -> código (PRIVADO)
    datos/landmarks/revisar_sin_mano.csv         fotos donde no se detectó la mano

Ejemplos (Windows, con el entorno activado):

    python scripts\\extraer_landmarks.py --origen "D:\\Dataset LSB" --solo-inventario
    python scripts\\extraer_landmarks.py --origen "D:\\Dataset LSB" --procesos 4

Si se interrumpe, al volver a ejecutarlo continúa donde quedó (salta las
combinaciones de seña y persona que ya tienen su .npy). Use --sobrescribir
para rehacer todo.
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

import numpy as np  # noqa: E402

from sibi.modelo import dataset as ds  # noqa: E402
from sibi.modelo.landmarks import LARGO_SECUENCIA, N_VALORES, muestrear_indices  # noqa: E402

LADO_MAXIMO = 960  # se reduce la foto antes de MediaPipe: más rápido, igual de preciso
COLUMNAS_XYZ = [f"{eje}{i}" for i in range(21) for eje in "xyz"]

_extractor = None  # uno por proceso


def _iniciar_proceso(ruta_modelo: str, confianza: float, espejar: bool) -> None:
    global _extractor
    from sibi.modelo.landmarks import ExtractorLandmarks

    _extractor = ExtractorLandmarks("imagen", Path(ruta_modelo), confianza, espejar)


def _leer_imagen(ruta: Path):
    import cv2

    # np.fromfile + imdecode admite rutas con tildes y Ñ en Windows (cv2.imread no).
    datos = np.fromfile(str(ruta), dtype=np.uint8)
    img = cv2.imdecode(datos, cv2.IMREAD_COLOR)
    return _reducir(img) if img is not None else None


def _reducir(img):
    import cv2

    alto, ancho = img.shape[:2]
    lado = max(alto, ancho)
    if lado > LADO_MAXIMO:
        f = LADO_MAXIMO / lado
        img = cv2.resize(img, (int(ancho * f), int(alto * f)), interpolation=cv2.INTER_AREA)
    return img


def _procesar_video(ruta: Path) -> tuple[np.ndarray | None, int, int]:
    """Toma 30 fotogramas repartidos en el video. Devuelve (30x63, total, con_mano)."""
    import cv2

    cap = cv2.VideoCapture(str(ruta))
    if not cap.isOpened():
        return None, 0, 0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:  # algunos formatos no informan el total: se cuenta
        while cap.grab():
            total += 1
        cap.release()
        cap = cv2.VideoCapture(str(ruta))
    elegidos = set(muestrear_indices(total, LARGO_SECUENCIA).tolist())
    por_indice: dict[int, np.ndarray] = {}
    i = 0
    while i < total and cap.grab():
        if i in elegidos:
            ok, frame = cap.retrieve()
            if ok:
                r = _extractor.procesar(_reducir(frame))
                por_indice[i] = r.valores if r else np.zeros(N_VALORES, np.float32)
        i += 1
    cap.release()
    if not por_indice:
        return None, total, 0
    secuencia = np.stack([por_indice.get(j, np.zeros(N_VALORES, np.float32)) for j in muestrear_indices(total)])
    con_mano = int(np.any(secuencia, axis=1).sum())
    return secuencia, total, con_mano


def _procesar_grupo(tarea: dict) -> dict:
    """Procesa todas las fotos o videos de una seña y una persona."""
    salida = Path(tarea["salida"])
    salida.parent.mkdir(parents=True, exist_ok=True)
    sin_mano: list[str] = []
    filas: list[list] = []
    muestras: list[np.ndarray] = []
    for ruta_txt in tarea["archivos"]:
        ruta = Path(ruta_txt)
        try:
            if tarea["tipo"] == "imagen":
                img = _leer_imagen(ruta)
                if img is None:
                    sin_mano.append(f"{ruta_txt}|no se pudo abrir (¿HEIC o archivo dañado?)")
                    continue
                r = _extractor.procesar(img)
                if r is None:
                    sin_mano.append(f"{ruta_txt}|no se detectó la mano")
                    continue
                muestras.append(r.valores)
                filas.append([ruta.name, r.mano, f"{r.confianza:.3f}", *np.round(r.valores, 6)])
            else:
                seq, total, con_mano = _procesar_video(ruta)
                if seq is None or con_mano < LARGO_SECUENCIA // 2:
                    sin_mano.append(f"{ruta_txt}|video con mano en {con_mano} de {LARGO_SECUENCIA} fotogramas")
                    continue
                muestras.append(seq)
                filas.append([ruta.name, total, con_mano])
        except Exception as e:  # un archivo dañado no debe detener 24 GB de trabajo
            sin_mano.append(f"{ruta_txt}|error: {e}")
    forma_vacia = (0, N_VALORES) if tarea["tipo"] == "imagen" else (0, LARGO_SECUENCIA, N_VALORES)
    arreglo = np.stack(muestras).astype(np.float32) if muestras else np.zeros(forma_vacia, np.float32)
    np.save(salida, arreglo)
    encabezado = (
        ["archivo", "mano", "confianza", *COLUMNAS_XYZ]
        if tarea["tipo"] == "imagen"
        else ["archivo", "fotogramas_totales", "fotogramas_con_mano"]
    )
    with open(salida.with_suffix(".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(encabezado)
        w.writerows(filas)
    return {"sena": tarea["sena"], "persona": tarea["codigo"], "tipo": tarea["tipo"],
            "archivos": len(tarea["archivos"]), "muestras": len(muestras), "sin_mano": sin_mano}


def _mapeo_personas(ruta: Path, personas: list[str]) -> dict[str, str]:
    """Mantiene estable el código de cada persona entre ejecuciones."""
    mapeo: dict[str, str] = {}
    if ruta.exists():
        with open(ruta, encoding="utf-8") as f:
            mapeo = {r["persona"]: r["codigo"] for r in csv.DictReader(f)}
    nuevas = sorted(set(personas) - set(mapeo))
    siguiente = max([int(c[1:]) for c in mapeo.values()] + [0]) + 1
    for p in nuevas:
        mapeo[p] = f"P{siguiente:02d}"
        siguiente += 1
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["persona", "codigo"])
        w.writerows(sorted(mapeo.items(), key=lambda x: x[1]))
    return mapeo


def _imprimir_inventario(inv: ds.Inventario) -> None:
    conteo = inv.conteo()
    personas = sorted({p for _, p in conteo})
    senas = sorted({s for s, _ in conteo}, key=lambda s: (s.isdigit(), int(s) if s.isdigit() else 0, s))
    print(f"\nOrganización detectada: {inv.estructura}")
    print(f"Fotos: {sum(c['imagen'] for c in conteo.values())}   Videos: {sum(c['video'] for c in conteo.values())}"
          f"   Personas: {len(personas)}   Señas: {len(senas)}   Archivos ignorados: {len(inv.ignorados)}\n")
    print(f"{'Seña':<6}{'Personas':>9}{'Fotos':>8}{'Videos':>8}  Aviso")
    por_sena = inv.personas_por_sena()
    for s in senas:
        fotos = sum(c["imagen"] for (ss, _), c in conteo.items() if ss == s)
        videos = sum(c["video"] for (ss, _), c in conteo.items() if ss == s)
        n = len(por_sena[s])
        aviso = f"menos de {ds.MINIMO_PERSONAS} personas" if n < ds.MINIMO_PERSONAS else ""
        print(f"{s:<6}{n:>9}{fotos:>8}{videos:>8}  {aviso}")
    _revisar_nombres_personas(inv, senas, por_sena)
    if "SIN_PERSONA" in personas:
        print("\nATENCIÓN: hay archivos sin persona. Sin persona no se puede separar entrenamiento y prueba.")
        print("Organice las fotos en subcarpetas por persona o use --patron-persona.")
    if inv.ignorados:
        print("\nPrimeros archivos ignorados (extensión no admitida o fuera de una carpeta de seña):")
        for r in inv.ignorados[:10]:
            print("  ", r)


PATRON_GENERICO = re.compile(r"^(nueva carpeta|new folder|carpeta|folder|persona|estudiante|p)?\s*\(?\d*\)?$", re.I)


def _avisar_posiciones(origen: Path) -> None:
    """Muestra el orden usado y avisa si alguna letra tiene distinta cantidad de subcarpetas."""
    print("\nEstudiante identificado por la POSICIÓN de la subcarpeta (orden natural: «Nueva carpeta», "
          "«Nueva carpeta (2)» … «(10)»).")
    por_sena: dict[str, list[str]] = {}
    for (sena, sub), codigo in sorted(ds.posiciones_personas(origen).items(), key=lambda x: x[1]):
        por_sena.setdefault(sena, []).append(sub)
    if not por_sena:
        return
    cantidades = {s: len(v) for s, v in por_sena.items()}
    comun = max(set(cantidades.values()), key=list(cantidades.values()).count)
    ejemplo = next(s for s in sorted(cantidades, key=ds.orden_natural) if cantidades[s] == comun)
    print(f"Orden en la carpeta {ejemplo}: " + ", ".join(f"Est{i:02d}={n}" for i, n in enumerate(por_sena[ejemplo], 1)))
    distintas = {s: n for s, n in cantidades.items() if n != comun}
    if distintas:
        print(f"AVISO: la mayoría de las letras tiene {comun} subcarpetas, pero "
              + ", ".join(f"{s} tiene {n}" for s, n in sorted(distintas.items())) + ".")
        print("       En esas letras la posición podría no corresponder al mismo estudiante: revíselas antes de")
        print("       extraer (por ejemplo, si falta un estudiante, cree su subcarpeta vacía en el mismo lugar).")


def _revisar_nombres_personas(inv: ds.Inventario, senas: list[str], por_sena: dict[str, set[str]]) -> None:
    """Muestra cómo se llaman las subcarpetas de persona y avisa si conviene revisarlas.

    Cada subcarpeta dentro de una letra se toma como una persona distinta. Si los
    nombres son genéricos («Nueva carpeta (2)»), el script supone que la misma
    subcarpeta es el mismo estudiante en todas las letras.
    """
    nombres = sorted({p for ps in por_sena.values() for p in ps})
    print(f"\nSubcarpetas de persona encontradas ({len(nombres)}): {', '.join(nombres[:20])}"
          + (" ..." if len(nombres) > 20 else ""))
    genericos = [n for n in nombres if PATRON_GENERICO.match(n.strip()) and not n.startswith("Est")]
    conteos = {len(por_sena[s]) for s in senas}
    if genericos:
        print("AVISO: los nombres de las subcarpetas son genéricos. Se toma cada subcarpeta como un estudiante")
        print("       distinto, y la subcarpeta con el mismo nombre como el MISMO estudiante en todas las letras.")
        print("       Si en cada letra el orden de los estudiantes es distinto, renombre las subcarpetas con el")
        print("       nombre o un código del estudiante (Est01, Est02...) para que la separación por persona sea correcta.")
    if len(conteos) > 1:
        print(f"AVISO: no todas las señas tienen el mismo número de subcarpetas ({min(conteos)} a {max(conteos)}).")
    solo_una = [n for n in nombres if sum(n in por_sena[s] for s in senas) == 1 and len(senas) > 1]
    if solo_una and len(solo_una) < len(nombres):
        print(f"AVISO: {len(solo_una)} subcarpetas aparecen en una sola seña: {', '.join(solo_una[:10])}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--origen", required=True, type=Path, help="Carpeta con las subcarpetas A ... Z y 1 ... 10")
    p.add_argument("--destino", type=Path, default=None,
                   help="Carpeta de salida (por defecto datos/landmarks, o datos/landmarks_prueba con --limite)")
    p.add_argument("--estructura", default="auto", choices=["auto", "sena/persona", "persona/sena", "sena"])
    p.add_argument("--persona-por", default="auto", choices=["auto", "posicion", "nombre"],
                   help="Cómo identificar al estudiante en carpetas seña/persona: por la POSICIÓN de la subcarpeta "
                        "(la 1.ª de A es la 1.ª de B) o por su NOMBRE. auto: posición si los nombres son genéricos.")
    p.add_argument("--patron-persona", default=None,
                   help=r"Regex para sacar la persona del nombre del archivo, ej. '^(?P<persona>[^_]+)_'")
    p.add_argument("--procesos", type=int, default=max(1, (mp.cpu_count() or 2) // 2))
    p.add_argument("--confianza", type=float, default=0.5)
    p.add_argument("--sin-espejo", action="store_true", help="No espejar las manos izquierdas")
    p.add_argument("--limite", type=int, default=0, help="Máximo de archivos por seña y persona (para probar)")
    p.add_argument("--sobrescribir", action="store_true")
    p.add_argument("--repartir", action="store_true", help="Volver a sortear la partición por personas")
    p.add_argument("--semilla", type=int, default=42)
    p.add_argument("--solo-inventario", action="store_true", help="Solo contar archivos, sin procesar")
    a = p.parse_args(argv)

    if a.destino is None:
        a.destino = RAIZ_REPO / "datos" / ("landmarks_prueba" if a.limite else "landmarks")
    if not a.origen.is_dir():
        print(f"No existe la carpeta {a.origen}")
        return 1
    print("Revisando carpetas (puede tardar con 24 GB)...")
    inv = ds.inventariar(a.origen, a.estructura, a.patron_persona)
    por_posicion = a.persona_por == "posicion" or (
        a.persona_por == "auto" and inv.estructura == "sena/persona"
        and any(PATRON_GENERICO.match(x.persona.strip()) for x in inv.archivos))
    if por_posicion:
        _avisar_posiciones(a.origen)
        inv = ds.inventariar(a.origen, a.estructura, a.patron_persona, por_posicion=True)
    _imprimir_inventario(inv)
    if a.solo_inventario or not inv.archivos:
        return 0

    from sibi.modelo.landmarks import asegurar_modelo

    ruta_modelo = asegurar_modelo()
    try:  # se prueba MediaPipe aquí: si falla dentro de los procesos, el script se quedaría colgado
        _iniciar_proceso(str(ruta_modelo), a.confianza, not a.sin_espejo)
    except Exception as e:
        print(f"\nNo se pudo iniciar MediaPipe: {e}")
        print("Revise que instaló los requisitos con Python 3.11 o 3.12 de 64 bits (ver README).")
        return 1
    destino: Path = a.destino
    mapeo = _mapeo_personas(destino / "personas_mapeo.csv", [x.persona for x in inv.archivos])

    grupos: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for x in inv.archivos:
        grupos[(x.tipo, x.sena, x.persona)].append(str(x.ruta))
    tareas = []
    for (tipo, sena, persona), archivos in sorted(grupos.items()):
        carpeta = "estaticas" if tipo == "imagen" else "dinamicas"
        salida = destino / carpeta / sena / f"{mapeo[persona]}.npy"
        if salida.exists() and not a.sobrescribir:
            continue
        tareas.append({"tipo": tipo, "sena": sena, "codigo": mapeo[persona], "salida": str(salida),
                       "archivos": archivos[: a.limite] if a.limite else archivos})
    print(f"\nGrupos por procesar: {len(tareas)} (ya hechos: {len(grupos) - len(tareas)})")

    inicio = time.time()
    revisar: list[str] = []
    registro: list[dict] = []
    args_ini = (str(ruta_modelo), a.confianza, not a.sin_espejo)
    if a.procesos > 1 and len(tareas) > 1:
        with mp.Pool(a.procesos, initializer=_iniciar_proceso, initargs=args_ini) as pool:
            resultados = pool.imap_unordered(_procesar_grupo, tareas)
            revisar += _avance(resultados, len(tareas), inicio, registro)
    else:
        revisar += _avance(map(_procesar_grupo, tareas), len(tareas), inicio, registro)
    if registro:
        ds.registrar_muestras(destino, sorted(registro, key=lambda r: r["ruta_npy"]))

    if revisar:
        with open(destino / "revisar_sin_mano.csv", "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            for linea in revisar:
                w.writerow(linea.split("|", 1))
    _escribir_indice(destino)
    _escribir_particion(destino, sorted(set(mapeo.values())), a.repartir, a.semilla)
    print(f"\nListo en {(time.time() - inicio) / 60:.1f} min. Resultados en {destino}")
    if revisar:
        print(f"{len(revisar)} archivos sin mano detectada: vea revisar_sin_mano.csv")
    return 0


def _avance(resultados, total: int, inicio: float, registro: list[dict] | None = None) -> list[str]:
    revisar: list[str] = []
    for i, r in enumerate(resultados, start=1):
        revisar += r["sin_mano"]
        if registro is not None and r["muestras"]:
            carpeta = "estaticas" if r["tipo"] == "imagen" else "dinamicas"
            registro.append({"origen": "dataset", "usuario": "", "tipo": carpeta, "glosa": r["sena"],
                             "participante": r["persona"], "ruta_npy": f"{carpeta}/{r['sena']}/{r['persona']}.npy",
                             "fila_inicio": 0, "fila_fin": r["muestras"]})
        transcurrido = time.time() - inicio
        restante = transcurrido / i * (total - i)
        print(f"[{i}/{total}] {r['tipo']:<6} {r['sena']:<4} {r['persona']}: {r['muestras']}/{r['archivos']} "
              f"muestras  (faltan ~{restante / 60:.0f} min)", flush=True)
    return revisar


def _escribir_indice(destino: Path) -> None:
    filas = []
    for carpeta in ("estaticas", "dinamicas"):
        for npy in sorted((destino / carpeta).glob("*/*.npy")):
            filas.append([carpeta, npy.parent.name, npy.stem, len(np.load(npy, mmap_mode="r"))])
    with open(destino / "indice.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tipo", "sena", "persona", "muestras"])
        w.writerows(filas)
    personas_por_sena: dict[tuple[str, str], set[str]] = defaultdict(set)
    for tipo, sena, persona, n in filas:
        if n:
            personas_por_sena[(tipo, sena)].add(persona)
    faltan = [f"{s} ({t}, {len(p)})" for (t, s), p in sorted(personas_por_sena.items()) if len(p) < ds.MINIMO_PERSONAS]
    if faltan:
        print(f"\nSeñas con menos de {ds.MINIMO_PERSONAS} personas válidas: {', '.join(faltan)}")


def _escribir_particion(destino: Path, codigos: list[str], repartir: bool, semilla: int) -> None:
    ruta = destino / "particion.json"
    if ruta.exists() and not repartir:
        anterior = json.loads(ruta.read_text(encoding="utf-8"))
        conocidas = {c for lista in anterior.values() for c in lista}
        nuevas = [c for c in codigos if c not in conocidas]
        if nuevas:  # personas nuevas van a entrenamiento para no alterar la prueba
            anterior["entrenamiento"] = sorted(anterior["entrenamiento"] + nuevas)
            ruta.write_text(json.dumps(anterior, indent=2, ensure_ascii=False), encoding="utf-8")
        return
    if len(codigos) < 3:
        print("Hay menos de 3 personas: no se generó particion.json.")
        return
    particion = ds.particionar_personas(codigos, semilla=semilla)
    ruta.write_text(json.dumps(particion, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Partición por personas:", {k: len(v) for k, v in particion.items()})


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
