import numpy as np

from sibi.modelo.traductor_texto import TraductorTexto
from sibi.modelo.videoteca import Videoteca, glosa_de_archivo, nombre_archivo


def _video(ruta):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"x")
    return ruta


def test_nombres_seguros_para_windows():
    assert nombre_archivo("Niño") == "NIENIEO"
    assert nombre_archivo("¡Por favor!") == "POR_FAVOR"
    assert glosa_de_archivo("POR_FAVOR") == "POR FAVOR"
    assert glosa_de_archivo("NIENIEO") == "NIÑO"


def test_agregar_sinonimos_y_eliminar(tmp_path):
    origen = _video(tmp_path / "entrada" / "grabacion.mp4")
    vt = Videoteca(tmp_path / "videos")
    e = vt.agregar("Gracias", origen, "muchas gracias, te agradezco")
    assert e.ruta.name == "GRACIAS.mp4" and e.ruta.exists() and origen.exists()
    assert e.sinonimos == ["MUCHAS GRACIAS", "TE AGRADEZCO"]
    vt2 = Videoteca(tmp_path / "videos")  # se relee desde indice.csv
    assert vt2.buscar("gracias").sinonimos == ["MUCHAS GRACIAS", "TE AGRADEZCO"]
    vt2.eliminar("GRACIAS")
    assert not e.ruta.exists() and Videoteca(tmp_path / "videos").buscar("GRACIAS") is None


def _traductor(tmp_path):
    origen, tmp_path = tmp_path / "origen", tmp_path / "videos"
    vt = Videoteca(tmp_path)
    for letra in ("A", "N", "Ñ", "O", "CH", "J", "U"):
        vt.agregar(letra, _video(origen / f"{letra}.mp4"), origen="letra")
    vt.agregar("POR FAVOR", _video(origen / "pf.mp4"))
    vt.agregar("GRACIAS", _video(origen / "g.mp4"), "muchas gracias")
    vt.agregar("CASA", _video(origen / "c.mp4"))
    vt.agregar("NIÑO", _video(origen / "n.mp4"))
    return TraductorTexto(tmp_path, dsn=None, usar_sbert=False)


def test_frases_de_varias_palabras_y_sinonimos(tmp_path):
    t = _traductor(tmp_path)
    assert [s.glosa for s in t.traducir("Por favor, muchas gracias")] == ["POR FAVOR", "GRACIAS"]
    assert [s.glosa for s in t.traducir("las casas")][-1] == "CASA"  # plural
    assert [s.glosa for s in t.traducir("niña")] == ["NIÑO"]  # femenino
    assert [s.glosa for s in t.traducir("Juan")] == ["J", "U", "A", "N"]  # deletreo
    assert "A" not in t.vocabulario() and "POR FAVOR" in t.vocabulario()


class _SbertFalso:
    """Embeddings de juguete: «agradezco» se parece a GRACIAS."""

    grupos = {"gracias": 0, "muchas gracias": 0, "te agradezco": 0, "agradezco": 0, "casa": 1, "hogar": 1}

    def encode(self, textos, normalize_embeddings=True):
        uno = isinstance(textos, str)
        res = []
        for t in [textos] if uno else textos:
            v = np.zeros(8, np.float32)
            v[self.grupos.get(t, 2 + len(t) % 6)] = 1.0
            res.append(v)
        return res[0] if uno else np.stack(res)


def test_busqueda_por_significado_sin_base_de_datos(tmp_path):
    t = _traductor(tmp_path)
    t._usar_sbert, t._sbert = True, _SbertFalso()
    assert [s.glosa for s in t.traducir("te agradezco")] == ["GRACIAS"]
    assert [s.glosa for s in t.traducir("mi hogar")][-1] == "CASA"


def test_letras_como_imagen_webp(tmp_path):
    vt = Videoteca(tmp_path / "videos")
    vt.agregar("A", _video(tmp_path / "o" / "a.webp"), origen="letra")
    vt.agregar("J", _video(tmp_path / "o" / "j.mp4"), origen="letra")
    t = TraductorTexto(tmp_path / "videos", dsn=None, usar_sbert=False)
    rutas = [s.ruta_video for s in t.traducir("ja")]
    assert rutas[0].endswith("J.mp4") and rutas[1].endswith("A.webp")
    # reemplazar un clip viejo .mp4 por la imagen .png borra el archivo anterior
    vt.agregar("J", _video(tmp_path / "o" / "j2.webp"), origen="letra")
    assert not (tmp_path / "videos" / "letras" / "J.mp4").exists()
