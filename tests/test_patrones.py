import pytest

from bingo777.juego.patrones import (
    MODO_CARTON_LLENO,
    MODO_ESQUINAS,
    MODO_LINEA,
    es_bingo,
    patrones_cumplidos,
)

CARTON = {
    "B": [1, 2, 3, 4, 5],
    "I": [16, 17, 18, 19, 20],
    "N": [31, 32, None, 34, 35],
    "G": [46, 47, 48, 49, 50],
    "O": [61, 62, 63, 64, 65],
}

FILA_0 = {1, 16, 31, 46, 61}
COLUMNA_B = {1, 2, 3, 4, 5}
DIAGONAL = {1, 17, 34, 49, 65}


def test_linea_horizontal():
    assert es_bingo(CARTON, FILA_0, MODO_LINEA)
    assert not es_bingo(CARTON, FILA_0, MODO_CARTON_LLENO)
    assert "fila 1" in patrones_cumplidos(CARTON, FILA_0)


def test_linea_vertical():
    assert es_bingo(CARTON, COLUMNA_B, MODO_LINEA)
    assert "columna B" in patrones_cumplidos(CARTON, COLUMNA_B)


def test_diagonal_usa_el_centro_libre():
    assert es_bingo(CARTON, DIAGONAL, MODO_LINEA)
    assert "diagonal" in patrones_cumplidos(CARTON, DIAGONAL)


def test_esquinas():
    esquinas = {1, 5, 61, 65}
    assert es_bingo(CARTON, esquinas, MODO_ESQUINAS)
    assert es_bingo(CARTON, esquinas, MODO_LINEA)
    assert not es_bingo(CARTON, {1, 5, 61}, MODO_ESQUINAS)


def test_carton_lleno():
    todos = {numero for columna in CARTON.values() for numero in columna if numero is not None}
    assert es_bingo(CARTON, todos, MODO_CARTON_LLENO)
    assert "cartón lleno" in patrones_cumplidos(CARTON, todos)
    assert not es_bingo(CARTON, todos - {65}, MODO_CARTON_LLENO)


def test_cantada_falsa():
    assert not es_bingo(CARTON, {1, 2, 3}, MODO_LINEA)
    assert patrones_cumplidos(CARTON, {1, 2, 3}) == []


def test_modo_desconocido():
    with pytest.raises(ValueError):
        es_bingo(CARTON, set(), "inventado")
