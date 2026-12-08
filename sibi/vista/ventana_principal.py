"""Ventana principal (monitor 1, operador u oyente): barra superior y las 10 pantallas del Figma.

La Vista no procesa nada: muestra datos y avisa al Controlador con señales.
"""
from __future__ import annotations

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from . import tema
from .componentes import BarraSuperior, Insignia, Toast, boton
from .pantalla_admin import PantallaAdmin
from .pantalla_entrenar import PantallaCaptura, PantallaResultado, PantallaTipoSena
from .pantalla_inicio import PantallaInicio
from .pantalla_traducir import PantallaTraducir

MIGAS = {
    "inicio": "Inicio",
    "traducir": "Inicio · Traducir",
    "entrenar": "Inicio · Entrenar",
    "captura": "Inicio · Entrenar · Captura de muestras",
    "resultado": "Inicio · Entrenar · Resultado",
    "admin": "Inicio · Administración",
}


class VentanaPrincipal(QMainWindow):
    abrir_config = pyqtSignal()
    pedir_admin = pyqtSignal()
    cerrar_sesion = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("SIBI-LSB · Intérprete de Lengua de Señas Boliviana")
        self.setWindowIcon(tema.QIcon(str(tema.RECURSOS / "icono.png")))
        self.setMinimumSize(1100, 720)
        self.resize(1280, 800)

        self.barra = BarraSuperior()
        self.btn_config = boton("Cámara y pantallas", "fantasma", "pantalla", tema.TEXTO)
        self.btn_config.clicked.connect(self.abrir_config.emit)
        self.chip_sesion = Insignia("Docente", tema.NARANJA_SUAVE, "#5A2E00")
        self.btn_salir = boton("Cerrar sesión", "fantasma", "salir", tema.TEXTO)
        self.btn_salir.clicked.connect(self.cerrar_sesion.emit)
        self.btn_admin = boton("Administración", "fantasma", "escudo", tema.TEXTO)
        self.btn_admin.clicked.connect(self.pedir_admin.emit)
        for w in (self.chip_sesion, self.btn_salir, self.btn_config, self.btn_admin):
            self.barra.derecha.addWidget(w)

        self.inicio = PantallaInicio()
        self.traducir = PantallaTraducir()
        self.entrenar = PantallaTipoSena()
        self.captura = PantallaCaptura()
        self.resultado = PantallaResultado()
        self.admin = PantallaAdmin()
        self.pantallas = {"inicio": self.inicio, "traducir": self.traducir, "entrenar": self.entrenar,
                          "captura": self.captura, "resultado": self.resultado, "admin": self.admin}
        self.pila = QStackedWidget()
        for w in self.pantallas.values():
            self.pila.addWidget(w)

        central = QWidget()
        central.setObjectName("fondo")
        capa = QVBoxLayout(central)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        capa.addWidget(self.barra)
        capa.addWidget(self.pila, stretch=1)
        self.setCentralWidget(central)
        self.toast = Toast(central)
        self.actual = "inicio"
        self.sesion(None)

    def ir(self, nombre: str) -> None:
        self.actual = nombre
        self.pila.setCurrentWidget(self.pantallas[nombre])
        migas = MIGAS[nombre]
        if nombre == "captura":
            migas = "Inicio · Entrenar · " + ("Señas con movimiento" if self.captura.tipo == "dinamicas" else "Señas estáticas")
        self.barra.poner_migas(migas)
        con_sesion = nombre in ("entrenar", "captura", "resultado")
        self.chip_sesion.setVisible(con_sesion and self._usuario is not None)
        self.btn_salir.setVisible(con_sesion and self._usuario is not None)
        self.btn_admin.setVisible(nombre in ("inicio", "traducir"))
        self.btn_config.setVisible(nombre in ("inicio", "traducir"))

    def sesion(self, usuario) -> None:
        """Muestra «Docente: nombre» en la barra mientras hay una sesión abierta."""
        self._usuario = usuario
        if usuario is not None:
            rol = "Administrador" if usuario.rol == "administrador" else "Docente"
            self.chip_sesion.poner(f"{rol}: {usuario.nombres}", tema.NARANJA_SUAVE, "#5A2E00")
            self.admin.permisos(usuario.rol)
        self.ir(self.actual)

    def mensaje(self, texto: str) -> None:
        self.toast.mostrar(texto)
