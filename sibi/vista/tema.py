"""Tema visual de SIBI-SLB, tomado de la página «01 · Fundamentos» del Figma.

Colores, tipografía (Fredoka para títulos y botones, Nunito para textos),
iconos de trazo y la hoja de estilos Qt (QSS) de todos los componentes.
"""
from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QByteArray, QRectF, QSize, Qt
from PyQt5.QtGui import QFontDatabase, QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

RECURSOS = Path(__file__).with_name("recursos")

# --- Paleta (Figma: Paleta de colores) ---------------------------------
AZUL_MARINO = "#1B4F8F"   # primario/azul-marino
AZUL = "#2563EB"          # primario/azul
AZUL_SUAVE = "#DCE9F8"    # primario/azul-suave
NARANJA = "#F28C28"       # acento/naranja
NARANJA_SUAVE = "#FDE8CF"  # acento/naranja-suave
TEXTO = "#1F2933"         # texto/principal
TEXTO_2 = "#4B5563"       # texto/secundario
TEXTO_3 = "#6B7280"       # texto/terciario
BLANCO = "#FFFFFF"        # texto/inverso, fondo/superficie
FONDO = "#F5F7FA"         # fondo/app
FONDO_SUTIL = "#F9FAFB"   # fondo/sutil
FONDO_CAMARA = "#1F2933"  # fondo/camara
BORDE = "#E5E7EB"         # borde/default
BORDE_FUERTE = "#9CA3AF"  # borde/fuerte
EXITO = "#2E7D32"
EXITO_SUAVE = "#E3F1E4"
ERROR = "#B42318"
ERROR_SUAVE = "#FDECEC"

TITULOS = "Fredoka"
TEXTOS = "Nunito"


def cargar_fuentes() -> None:
    for archivo in (RECURSOS / "fuentes").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(archivo))


# --- Iconos (Figma: Icono/*, trazo 2 px, 24 x 24) -----------------------
_TRAZOS = {
    "mano": '<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V11m0-6.5V4a1.5 1.5 0 0 1 3 0v7m0-6a1.5 1.5 0 0 1 3 0v6m0-4a1.5 1.5 0 0 1 3 0v6a7 7 0 0 1-7 7h-1.5a6 6 0 0 1-4.8-2.4L3.5 14a1.6 1.6 0 0 1 2.4-2.1L8 14"/>',
    "texto": '<path d="M4 6V4h16v2M12 4v16M9 20h6"/>',
    "entrenar": '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5M22 9v6"/>',
    "capas": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/><path d="M3 17l9 5 9-5"/>',
    "candado": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "escudo": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    "cerrar": '<path d="M6 6l12 12M18 6L6 18"/>',
    "check": '<path d="M5 12l5 5L20 7"/>',
    "alerta": '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/>',
    "usuarios": '<circle cx="9" cy="8" r="3.5"/><path d="M2 20c0-3.5 3-6 7-6s7 2.5 7 6"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14c2.5.6 4 2.8 4 6"/>',
    "lista": '<path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    "historial": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    "buscar": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "salir": '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10"/>',
    "volver": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "camara": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10l5-3v10l-5-3"/>',
    "microfono": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "altavoz": '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9a4 4 0 0 1 0 6M19 6a8 8 0 0 1 0 12"/>',
    "play": '<path d="M7 4l13 8-13 8z"/>',
    "pantalla": '<rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "clip": '<path d="M21 11l-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7"/>',
}


def icono_svg(nombre: str, color: str = TEXTO, grosor: float = 2.0) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{grosor}" stroke-linecap="round" stroke-linejoin="round">{_TRAZOS[nombre]}</svg>')


def pixmap_svg(svg: str, tam: QSize) -> QPixmap:
    render = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pix = QPixmap(tam * 2)  # el doble de resolución para pantallas de alta densidad
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    render.render(p, QRectF(0, 0, pix.width(), pix.height()))
    p.end()
    pix.setDevicePixelRatio(2)
    return pix


def icono(nombre: str, color: str = TEXTO, tam: int = 24) -> QIcon:
    return QIcon(pixmap_svg(icono_svg(nombre, color), QSize(tam, tam)))


def logo(alto: int = 40) -> QPixmap:
    svg = (RECURSOS / "logo.svg").read_text(encoding="utf-8")
    return pixmap_svg(svg, QSize(int(alto * 150 / 136), alto))


# --- Hoja de estilos ----------------------------------------------------
QSS = f"""
* {{ font-family: "{TEXTOS}", "Segoe UI", sans-serif; color: {TEXTO}; font-size: 14px; }}
QMainWindow, #fondo {{ background: {FONDO}; }}
QToolTip {{ background: {TEXTO}; color: {BLANCO}; border: none; padding: 6px; }}

#barraSuperior {{ background: {BLANCO}; border-bottom: 1px solid {BORDE}; }}
#marca {{ font-family: "{TITULOS}"; font-size: 17px; font-weight: 600; color: {AZUL_MARINO}; }}
#migas {{ font-size: 12px; color: {TEXTO_3}; }}

#tarjeta {{ background: {BLANCO}; border: 1px solid {BORDE}; border-radius: 16px; }}
#panelCamara {{ background: {FONDO_CAMARA}; border-radius: 16px; }}
#panelCamara QLabel {{ color: {BLANCO}; }}

#display {{ font-family: "{TITULOS}"; font-size: 34px; font-weight: 600; color: {AZUL_MARINO}; }}
#titulo {{ font-family: "{TITULOS}"; font-size: 26px; font-weight: 600; color: {AZUL_MARINO}; }}
#subtitulo {{ font-family: "{TITULOS}"; font-size: 20px; font-weight: 600; color: {AZUL_MARINO}; }}
#resultado {{ font-family: "{TITULOS}"; font-size: 40px; font-weight: 700; color: {AZUL_MARINO}; }}
#etiqueta {{ font-size: 12px; font-weight: 800; color: {TEXTO_2}; letter-spacing: 1px; }}
#secundario {{ color: {TEXTO_2}; }}
#terciario {{ color: {TEXTO_3}; font-size: 12px; }}
#error {{ color: {ERROR}; font-weight: 700; }}

QPushButton {{ font-family: "{TITULOS}"; font-size: 15px; font-weight: 600; border-radius: 10px;
               padding: 12px 20px; min-height: 22px; }}
QPushButton:disabled {{ background: #A7BBD6; color: {BLANCO}; border: none; }}
QPushButton[tipo="primario"] {{ background: {AZUL_MARINO}; color: {BLANCO}; border: none; }}
QPushButton[tipo="primario"]:hover {{ background: #163F73; }}
QPushButton[tipo="acento"] {{ background: {NARANJA}; color: {TEXTO}; border: none; }}
QPushButton[tipo="acento"]:hover {{ background: #E07C1A; }}
QPushButton[tipo="secundario"] {{ background: {BLANCO}; color: {AZUL_MARINO}; border: 2px solid {AZUL_MARINO}; }}
QPushButton[tipo="secundario"]:hover {{ background: {AZUL_SUAVE}; }}
QPushButton[tipo="peligro"] {{ background: {ERROR}; color: {BLANCO}; border: none; }}
QPushButton[tipo="peligro"]:hover {{ background: #8F1C13; }}
QPushButton[tipo="fantasma"] {{ background: {BLANCO}; color: {TEXTO}; border: 1px solid {BORDE_FUERTE}; }}
QPushButton[tipo="fantasma"]:hover {{ background: {FONDO}; }}
QPushButton[tipo="chico"] {{ background: {BLANCO}; color: {TEXTO}; border: 1px solid {BORDE_FUERTE};
                             padding: 6px 12px; font-size: 13px; border-radius: 8px; }}
QPushButton[tipo="chico"]:hover {{ background: {FONDO}; }}
QPushButton:focus {{ outline: none; border: 2px solid {AZUL}; }}

QPushButton[tipo="pestana"] {{ background: transparent; color: {AZUL_MARINO}; border: none; padding: 10px 16px; font-size: 14px; }}
QPushButton[tipo="pestana"]:checked {{ background: {AZUL_MARINO}; color: {BLANCO}; }}
#segmentado {{ background: {AZUL_SUAVE}; border-radius: 12px; }}

QPushButton[tipo="menu"] {{ background: transparent; color: {TEXTO_2}; border: none; text-align: left;
                            padding: 10px 12px; font-family: "{TEXTOS}"; font-weight: 600; font-size: 14px; }}
QPushButton[tipo="menu"]:checked {{ background: {AZUL_SUAVE}; color: {AZUL_MARINO}; }}
QPushButton[tipo="menu"]:hover:!checked {{ background: {FONDO}; }}

QPushButton[tipo="opcion"] {{ background: {BLANCO}; color: {TEXTO}; border: 2px solid #D1D5DB; text-align: left;
                              padding: 12px 16px; font-family: "{TEXTOS}"; }}
QPushButton[tipo="opcion"]:checked {{ background: {AZUL_SUAVE}; color: {AZUL_MARINO}; border: 3px solid {AZUL}; }}

QLineEdit, QTextEdit, QPlainTextEdit, QDateEdit, QComboBox {{
    background: {BLANCO}; border: 1px solid {BORDE_FUERTE}; border-radius: 10px; padding: 10px 12px; font-size: 15px; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border: 2px solid {AZUL}; }}
QLineEdit[invalido="true"], QPlainTextEdit[invalido="true"] {{ border: 2px solid {ERROR}; }}

QProgressBar {{ background: {BORDE}; border: none; border-radius: 5px; height: 10px; text-align: center; }}
QProgressBar::chunk {{ background: {NARANJA}; border-radius: 5px; }}

QTableWidget {{ background: {BLANCO}; border: 1px solid {BORDE}; border-radius: 12px; gridline-color: {BORDE}; }}
QTableWidget::item {{ padding: 6px; border-bottom: 1px solid {BORDE}; }}
QHeaderView::section {{ background: {FONDO_SUTIL}; color: {TEXTO_2}; font-size: 11px; font-weight: 800;
                        border: none; border-bottom: 1px solid {BORDE}; padding: 10px 6px; }}

QDialog {{ background: {BLANCO}; }}
QScrollArea {{ border: none; background: transparent; }}
#aviso {{ background: {NARANJA_SUAVE}; color: #5A2E00; border-radius: 10px; padding: 10px 14px; }}
#exito {{ background: {EXITO_SUAVE}; color: {EXITO}; border-radius: 10px; padding: 10px 14px; font-weight: 700; }}
#info {{ background: {AZUL_SUAVE}; color: {AZUL_MARINO}; border-radius: 10px; padding: 10px 14px; font-weight: 700; }}
#toast {{ background: {TEXTO}; color: {BLANCO}; border-radius: 10px; padding: 12px 18px; font-weight: 700; }}
"""

# Colores de las insignias de estado (Figma: Insignia de estado)
INSIGNIAS = {
    "Activo": (EXITO_SUAVE, EXITO), "Activa": (EXITO_SUAVE, EXITO), "activa": (EXITO_SUAVE, EXITO),
    "Inactivo": (BORDE, TEXTO_2), "Inactiva": (BORDE, TEXTO_2),
    "Pendiente": (NARANJA_SUAVE, "#5A2E00"), "En revisión": (NARANJA_SUAVE, "#5A2E00"),
    "Rechazado": (ERROR_SUAVE, ERROR), "Rechazada": (ERROR_SUAVE, ERROR),
    "Info": (AZUL_SUAVE, AZUL_MARINO),
}
