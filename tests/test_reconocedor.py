import numpy as np

from sibi.modelo.reconocedor import Reconocedor


class Falso:
    def __init__(self, sena, conf=0.95):
        self.sena, self.conf = sena, conf

    def predecir(self, _):
        return self.sena, self.conf


def fotograma(x=0.5):
    v = np.full(63, 0.5, np.float32)
    v[0] = x
    return v


def test_acepta_letra_solo_cuando_es_estable():
    r = Reconocedor(mlp=Falso("A"), estables=5, modo="estatico")
    aceptadas = [r.procesar(fotograma())[1] for _ in range(5)]
    assert aceptadas[:4] == [None] * 4 and aceptadas[4].sena == "A"


def test_no_repite_letra_hasta_que_se_retira_la_mano():
    r = Reconocedor(mlp=Falso("A"), estables=3, modo="estatico")
    salidas = [r.procesar(fotograma())[1] for _ in range(10)]
    assert sum(s is not None for s in salidas) == 1
    for _ in range(6):
        r.procesar(None)
    salidas = [r.procesar(fotograma())[1] for _ in range(3)]
    assert salidas[-1] is not None


def test_baja_confianza_no_escribe():
    r = Reconocedor(mlp=Falso("A", conf=0.4), estables=2, umbral=0.8, modo="estatico")
    assert all(r.procesar(fotograma())[1] is None for _ in range(10))


def test_modo_auto_usa_gru_si_hay_movimiento():
    r = Reconocedor(mlp=Falso("A"), gru=Falso("J"), estables=1, modo="auto")
    ultima = None
    for i in range(30):
        actual, _ = r.procesar(fotograma(0.2 + 0.02 * i))
        ultima = actual
    assert ultima.modelo == "GRU" and ultima.sena == "J"


def test_gru_dice_nada_entonces_usa_mlp():
    # la mano se mueve, pero la GRU dice «_nada» (movimiento sin seña dinámica): manda el MLP
    r = Reconocedor(mlp=Falso("A"), gru=Falso("_nada"), estables=1, modo="auto")
    for i in range(30):
        actual, aceptada = r.procesar(fotograma(0.2 + 0.02 * i))
    assert actual.modelo == "MLP" and actual.sena == "A"


def test_sena_dinamica_reemplaza_la_letra_base_recien_escrita():
    # mano quieta en «L» (el MLP escribe L) y enseguida se mueve: la GRU reconoce LL y reemplaza la L
    r = Reconocedor(mlp=Falso("L"), gru=Falso("LL"), estables=3, modo="auto")
    salidas = [r.procesar(fotograma(0.5))[1] for _ in range(10)]
    assert [s.sena for s in salidas if s] == ["L"]
    salidas = [r.procesar(fotograma(0.5 + 0.03 * i))[1] for i in range(30)]
    ll = [s for s in salidas if s]
    assert ll and ll[0].sena == "LL" and ll[0].reemplaza


def test_gru_nada_nunca_se_escribe():
    r = Reconocedor(gru=Falso("_nada"), estables=1, modo="dinamico")
    assert all(r.procesar(fotograma(0.2 + 0.02 * i))[1] is None for i in range(40))
