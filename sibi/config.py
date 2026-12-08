"""Configuración local del equipo (cámara y pantalla elegidas, rutas, conexión).

Se guarda en un archivo JSON del usuario de Windows, no en PostgreSQL, porque la
cámara y el monitor son propios de cada computadora (decisión 6 del diseño).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[1]


def carpeta_config() -> Path:
    base = os.environ.get("APPDATA")
    carpeta = Path(base) / "SIBI-LSB" if base else Path.home() / ".config" / "sibi-lsb"
    _migrar_carpeta_antigua(carpeta)
    return carpeta


def _migrar_carpeta_antigua(nueva: Path) -> None:
    """La app se llamó «SIBI-SLB» por error: si existe la carpeta vieja y aún no la nueva,
    se copia (config.json con la cámara, la pantalla y la conexión a PostgreSQL, y sibi.log)."""
    if nueva.exists():
        return
    vieja = nueva.with_name("SIBI-SLB" if nueva.name == "SIBI-LSB" else "sibi-slb")
    if vieja.is_dir():
        import shutil

        try:
            shutil.copytree(vieja, nueva)
        except OSError:
            pass


@dataclass
class Configuracion:
    camara_indice: int = 0
    pantalla_interpretacion: str = ""  # nombre del monitor elegido; vacío = el primero no principal
    senas_en_pantalla2: bool = True  # «Mostrar las señas en»: Pantalla 2 o solo la ventana principal
    modelo_mlp: str = str(RAIZ_REPO / "modelos" / "mlp.keras")
    modelo_gru: str = str(RAIZ_REPO / "modelos" / "gru.keras")
    carpeta_videos: str = str(RAIZ_REPO / "datos" / "videos_lsb")
    umbral_confianza: float = 0.80
    fotogramas_estables: int = 8
    modo_senas: str = "estatico"  # qué señas reconocer: "estatico" (MLP), "dinamico" (GRU) o "auto" (ambas)
    bd_dsn: str = field(default_factory=lambda: os.environ.get(
        "SIBI_BD", "postgresql://postgres:postgres@localhost:5432/sibi_lsb"))

    @classmethod
    def cargar(cls, ruta: Path | None = None) -> "Configuracion":
        ruta = ruta or carpeta_config() / "config.json"
        if ruta.exists():
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            validos = {k: v for k, v in datos.items() if k in cls.__dataclass_fields__}
            return cls(**validos)
        return cls()

    def guardar(self, ruta: Path | None = None) -> None:
        ruta = ruta or carpeta_config() / "config.json"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
