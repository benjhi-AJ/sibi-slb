"""Entrena el MLP (señas estáticas) o la GRU (señas dinámicas) con los landmarks extraídos.

    python scripts\\entrenar.py --tipo estaticas      # MLP, alfabeto y números
    python scripts\\entrenar.py --tipo dinamicas      # GRU, letras con movimiento

Usa la partición POR PERSONAS de datos/landmarks/particion.json: la exactitud
de prueba se mide con personas que el modelo nunca vio. Compara el resultado
con RNF-02 (85 % estáticas) y RNF-03 (80 % dinámicas). El modelo nuevo queda
activo y el anterior se guarda como versión anterior (RF-21).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ_REPO))

from sibi.modelo import entrenamiento as en  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tipo", choices=["estaticas", "dinamicas"], required=True)
    p.add_argument("--landmarks", type=Path, default=RAIZ_REPO / "datos" / "landmarks")
    p.add_argument("--salida", type=Path, default=RAIZ_REPO / "modelos")
    p.add_argument("--epocas", type=int, default=150)
    p.add_argument("--no-activar", action="store_true", help="Dejar el modelo como candidato sin activarlo")
    a = p.parse_args(argv)
    try:
        r = en.entrenar(a.tipo, a.landmarks, a.salida, epocas=a.epocas,
                        al_avanzar=lambda pct: print(f"\rEntrenando... {pct:3d} %", end="", flush=True))
    except (ValueError, FileNotFoundError) as e:
        print(f"No se pudo entrenar: {e}\nEjecute primero scripts/extraer_landmarks.py")
        return 1
    print(f"\n\n{'Seña':<8}{'Precisión':>10}{'Exhaust.':>10}{'F1':>8}{'n':>6}")
    for f in r.por_clase:
        print(f"{f['sena']:<8}{f['precision']:>10.2f}{f['exhaustividad']:>10.2f}{f['f1']:>8.2f}{f['soporte']:>6}")
    meta = en.META_GLOBAL[a.tipo]
    estado = "CUMPLE" if r.exactitud_global >= meta else "NO CUMPLE"
    print(f"\nExactitud con personas no vistas: {r.exactitud_global:.1%}  (meta {meta:.0%}: {estado})")
    if a.no_activar:
        print(f"Candidato guardado en {a.salida / (en.NOMBRE[a.tipo] + '_candidato.keras')}")
    else:
        en.activar_candidato(a.salida, a.tipo)
        print(f"Modelo v{r.version} activo en {a.salida / (en.NOMBRE[a.tipo] + '.keras')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
