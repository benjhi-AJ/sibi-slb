import numpy as np
import pytest

from sibi.modelo import dataset as ds


def crear(raiz, rutas):
    for r in rutas:
        p = raiz / r
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")


def test_estructura_sena_persona(tmp_path):
    crear(tmp_path, ["A/Juan/1.jpg", "A/Ana/2.JPG", "B/Juan/1.png", "10/Ana/v.mp4", "A/Juan/notas.txt"])
    inv = ds.inventariar(tmp_path)
    assert inv.estructura == "sena/persona"
    assert {(a.sena, a.persona, a.tipo) for a in inv.archivos} == {
        ("A", "Juan", "imagen"), ("A", "Ana", "imagen"), ("B", "Juan", "imagen"), ("10", "Ana", "video")}
    assert len(inv.ignorados) == 1


def test_estructura_persona_sena(tmp_path):
    crear(tmp_path, ["Juan/A/1.jpg", "Juan/b/1.jpg", "Ana/A/1.jpg"])
    inv = ds.inventariar(tmp_path)
    assert inv.estructura == "persona/sena"
    assert inv.personas_por_sena() == {"A": {"Juan", "Ana"}, "B": {"Juan"}}


def test_estructura_plana_con_patron(tmp_path):
    crear(tmp_path, ["A/juan_01.jpg", "A/ana_02.jpg", "Ñ/ana_01.jpg"])
    inv = ds.inventariar(tmp_path, patron_persona=r"^(?P<persona>[^_]+)_")
    assert inv.estructura == "sena"
    assert inv.personas_por_sena() == {"A": {"juan", "ana"}, "Ñ": {"ana"}}


def test_particion_por_personas_sin_mezclar():
    personas = [f"P{i:02d}" for i in range(1, 16)]
    part = ds.particionar_personas(personas)
    grupos = [set(v) for v in part.values()]
    assert set().union(*grupos) == set(personas)
    assert sum(len(g) for g in grupos) == 15  # nadie en dos particiones
    assert len(part["prueba"]) >= 2 and len(part["validacion"]) >= 2


def test_particion_minimo_cinco_personas():
    part = ds.particionar_personas(["P1", "P2", "P3", "P4", "P5"])
    assert (len(part["entrenamiento"]), len(part["validacion"]), len(part["prueba"])) == (3, 1, 1)


def test_particion_requiere_tres_personas():
    with pytest.raises(ValueError):
        ds.particionar_personas(["P1", "P2"])


def test_cargar_conjunto(tmp_path):
    for sena in ("A", "B"):
        (tmp_path / "estaticas" / sena).mkdir(parents=True)
        np.save(tmp_path / "estaticas" / sena / "P01.npy", np.ones((4, 63), np.float32))
    x, y, etiquetas = ds.cargar_conjunto(tmp_path, "estaticas", ["P01", "P02"])
    assert x.shape == (8, 63) and etiquetas == ["A", "B"] and sorted(set(y)) == [0, 1]


def test_orden_natural_como_windows():
    nombres = ["Nueva carpeta (10)", "Nueva carpeta (2)", "Nueva carpeta", "Nueva carpeta (3)"]
    assert sorted(nombres, key=ds.orden_natural) == [
        "Nueva carpeta", "Nueva carpeta (2)", "Nueva carpeta (3)", "Nueva carpeta (10)"]


def test_persona_por_posicion(tmp_path):
    crear(tmp_path, ["A/Nueva carpeta/1.jpg", "A/Nueva carpeta (2)/1.jpg", "A/Nueva carpeta (10)/1.jpg",
                     "B/Carpeta X/1.jpg", "B/Carpeta Y/1.jpg", "B/Carpeta Z/1.jpg"])
    inv = ds.inventariar(tmp_path, por_posicion=True)
    personas = {(a.sena, a.ruta.parent.name): a.persona for a in inv.archivos}
    assert personas[("A", "Nueva carpeta (10)")] == "Est03"
    assert personas[("B", "Carpeta X")] == "Est01" and personas[("A", "Nueva carpeta")] == "Est01"


def test_nombres_mayuscula_minuscula():
    from sibi.modelo.dataset import es_nombre_sena, normalizar_sena
    casos = {"Aa": "A", "CHch": "CH", "LLll": "LL", "Ññ": "Ñ", "RRrr": "RR",
             "LL": "LL", "a": "A", "10": "10", "Zz": "Z"}
    for carpeta, esperado in casos.items():
        assert es_nombre_sena(carpeta), carpeta
        assert normalizar_sena(carpeta) == esperado, carpeta
    assert not es_nombre_sena("Alm1")
