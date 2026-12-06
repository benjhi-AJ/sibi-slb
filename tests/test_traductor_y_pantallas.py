from sibi.modelo.traductor_texto import TraductorTexto, normalizar_texto


def test_normalizar_conserva_enie():
    assert normalizar_texto("Niño, canción") == "NIÑO, CANCION"


def test_traduce_por_palabra_y_deletrea(tmp_path):
    for nombre in ("HOLA", "A", "N", "Ñ", "CH", "O"):
        (tmp_path / f"{nombre}.mp4").write_bytes(b"x")
    t = TraductorTexto(tmp_path, dsn=None, usar_sbert=False)
    assert [s.glosa for s in t.traducir("¡Hola, Ñandú!")][:1] == ["HOLA"]
    assert [s.glosa for s in t.traducir("Ana")] == ["A", "N", "A"]
    assert [s.glosa for s in t.traducir("chaño")] == ["CH", "A", "Ñ", "O"]


def test_elegir_pantalla():
    from sibi.vista.pantallas import elegir_pantalla

    assert elegir_pantalla(["DISPLAY1"], "DISPLAY1") is None
    assert elegir_pantalla(["DISPLAY1", "DISPLAY2"], "DISPLAY1") == "DISPLAY2"
    assert elegir_pantalla(["D1", "D2", "D3"], "D1", "D3") == "D3"
    assert elegir_pantalla(["D1", "D2"], "D1", "D9") == "D2"  # la preferida se desconectó
