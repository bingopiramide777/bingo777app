import random

from bingo777.juego.cartones import (
    COLUMNAS,
    carton_valido,
    letra_de,
    nuevo_carton,
    numeros,
)


def test_carton_tiene_columnas_y_centro_libre():
    carton = nuevo_carton(random.Random(7))
    assert set(carton) == {"B", "I", "N", "G", "O"}
    for letra, minimo, maximo in COLUMNAS:
        columna = carton[letra]
        assert len(columna) == 5
        presentes = [numero for numero in columna if numero is not None]
        assert len(presentes) == (4 if letra == "N" else 5)
        assert all(minimo <= numero <= maximo for numero in presentes)
        assert len(set(presentes)) == len(presentes)
    assert carton["N"][2] is None


def test_mil_cartones_son_validos():
    rng = random.Random(2026)
    for _ in range(1000):
        carton = nuevo_carton(rng)
        assert carton_valido(carton)
        assert len(numeros(carton)) == 24


def test_carton_valido_rechaza_trampas():
    carton = nuevo_carton(random.Random(1))
    assert carton_valido(carton)

    roto = {**carton, "B": [1, 2, 3, 4, 99]}
    assert not carton_valido(roto)

    repetido = {**carton, "B": [1, 1, 3, 4, 5]}
    assert not carton_valido(repetido)

    con_centro = {**carton, "N": [31, 32, 33, 34, 35]}
    assert not carton_valido(con_centro)

    assert not carton_valido({})
    assert not carton_valido("no es un cartón")


def test_letra_de():
    assert letra_de(1) == "B"
    assert letra_de(15) == "B"
    assert letra_de(16) == "I"
    assert letra_de(45) == "N"
    assert letra_de(75) == "O"
