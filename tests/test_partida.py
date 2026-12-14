import random

from bingo777.juego.partida import (
    ESPERA_SEGUNDOS,
    FASE_CERRADA,
    FASE_ESPERA,
    FASE_JUEGO,
    FASE_TERMINADA,
    SORTEO_SEGUNDOS,
    Boleto,
    Partida,
)

SALA = {
    "id": 1,
    "slug": "dubai",
    "nombre": "Dubai",
    "modo": "linea",
    "precio_cents": 1000,
    "anfitrion_id": None,
}

CARTON_A = {
    "B": [1, 2, 3, 4, 5],
    "I": [16, 17, 18, 19, 20],
    "N": [31, 32, None, 34, 35],
    "G": [46, 47, 48, 49, 50],
    "O": [61, 62, 63, 64, 65],
}

CARTON_B = {
    "B": [6, 7, 8, 9, 10],
    "I": [21, 22, 23, 24, 25],
    "N": [36, 37, None, 39, 40],
    "G": [51, 52, 53, 54, 55],
    "O": [66, 67, 68, 69, 70],
}


class BomboFijo:
    def __init__(self, orden):
        self.orden = list(orden)

    @property
    def restantes(self):
        return len(self.orden)

    def sacar(self):
        return self.orden.pop(0) if self.orden else None


def crear_partida(bombo=None, anfitrion=False, ahora=0.0):
    sala = dict(SALA)
    if anfitrion:
        sala["anfitrion_id"] = 99
    partida = Partida(
        sala,
        [
            Boleto(1, 10, "Ana", CARTON_A, 1000),
            Boleto(2, 20, "Luis", CARTON_B, 1000),
        ],
        rng=random.Random(1),
        ahora=ahora,
    )
    if bombo is not None:
        partida.bombo = BomboFijo(bombo)
    return partida


def jugar_bolas(partida, bolas):
    partida.avanzar(ESPERA_SEGUNDOS)
    momento = ESPERA_SEGUNDOS
    for _ in bolas:
        partida.avanzar(momento)
        momento += SORTEO_SEGUNDOS


def test_estado_inicial():
    partida = crear_partida()
    estado = partida.estado(10)
    assert estado["fase"] == FASE_ESPERA
    assert estado["bote_cents"] == 2000
    assert estado["reparto"] == {"premio": 1600, "anfitrion": 0, "app": 400}
    assert estado["mis_cartones"][0]["ticket_id"] == 1


def test_la_espera_termina_y_empieza_el_sorteo():
    partida = crear_partida(bombo=[1, 16, 31, 46, 61])
    partida.avanzar(ESPERA_SEGUNDOS - 0.1)
    assert partida.fase == FASE_ESPERA
    partida.avanzar(ESPERA_SEGUNDOS)
    assert partida.fase == FASE_JUEGO


def test_sorteo_y_cantada_valida():
    partida = crear_partida(bombo=[1, 16, 31, 46, 61])
    jugar_bolas(partida, [1, 16, 31, 46, 61])
    assert partida.bolas == [1, 16, 31, 46, 61]
    assert partida.estado(10)["mis_cartones"][0]["bingo"] is True

    ok, mensaje = partida.reclamar(20)
    assert ok is False
    assert "rechazada" in mensaje
    assert partida.cantadas_falsas == 1

    ok, mensaje = partida.reclamar(10)
    assert ok is True
    assert partida.fase == FASE_TERMINADA
    resultado = partida.resultado
    assert resultado["ganador"] == "Ana"
    assert resultado["premio"] == 1600
    assert resultado["app"] == 400
    assert "fila 1" in resultado["patrones"]


def test_no_se_puede_cantar_tras_terminar():
    partida = crear_partida(bombo=[1, 16, 31, 46, 61])
    jugar_bolas(partida, [1, 16, 31, 46, 61])
    assert partida.reclamar(10)[0] is True
    assert partida.reclamar(10)[0] is False


def test_comision_del_anfitrion():
    partida = crear_partida(bombo=[1, 16, 31, 46, 61], anfitrion=True)
    jugar_bolas(partida, [1, 16, 31, 46, 61])
    assert partida.reclamar(10)[0] is True
    assert partida.resultado["premio"] == 1600
    assert partida.resultado["anfitrion"] == 200
    assert partida.resultado["app"] == 200
    assert sum(
        [partida.resultado["premio"], partida.resultado["anfitrion"], partida.resultado["app"]]
    ) == partida.resultado["bote"]


def test_sin_ganador_al_agotarse_el_bombo():
    partida = crear_partida(bombo=[75])
    jugar_bolas(partida, [75, None])
    assert partida.fase == FASE_TERMINADA
    assert partida.resultado["sin_ganador"] is True
    assert partida.resultado["app"] == 2000


def test_la_partida_se_cierra_despues_del_resultado():
    partida = crear_partida(bombo=[1, 16, 31, 46, 61])
    jugar_bolas(partida, [1, 16, 31, 46, 61])
    partida.reclamar(10)
    assert partida.fase == FASE_TERMINADA
    partida.avanzar(partida.fin + 9)
    assert partida.fase == FASE_CERRADA


def test_no_se_agregan_boletos_con_la_partida_empezada():
    partida = crear_partida()
    partida.avanzar(ESPERA_SEGUNDOS)
    assert partida.fase == FASE_JUEGO
    assert partida.agregar(Boleto(3, 30, "Eva", CARTON_A, 1000)) is False
