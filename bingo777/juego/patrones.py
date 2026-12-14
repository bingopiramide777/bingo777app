"""Patrones de premio sobre un cartón de 5x5."""

from __future__ import annotations

from .cartones import FILAS, LETRAS, Carton, rejilla

MODO_LINEA = "linea"
MODO_ESQUINAS = "esquinas"
MODO_CARTON_LLENO = "carton_lleno"
MODOS = (MODO_LINEA, MODO_ESQUINAS, MODO_CARTON_LLENO)

NOMBRES_MODO = {
    MODO_LINEA: "Línea",
    MODO_ESQUINAS: "Esquinas",
    MODO_CARTON_LLENO: "Cartón lleno",
}

LINEAS = tuple(
    [tuple((fila, columna) for columna in range(5)) for fila in range(5)]
    + [tuple((fila, columna) for fila in range(5)) for columna in range(5)]
    + [
        tuple((indice, indice) for indice in range(5)),
        tuple((indice, 4 - indice) for indice in range(5)),
    ]
)
ESQUINAS = ((0, 0), (0, 4), (4, 0), (4, 4))
TODAS = tuple((fila, columna) for fila in range(FILAS) for columna in range(5))


def _completa(celdas, grid, marcados: set[int]) -> bool:
    for fila, columna in celdas:
        valor = grid[fila][columna]
        if valor is not None and valor not in marcados:
            return False
    return True


def patrones_cumplidos(carton: Carton, marcados: set[int]) -> list[str]:
    grid = rejilla(carton)
    nombres: list[str] = []
    for indice, linea in enumerate(LINEAS):
        if _completa(linea, grid, marcados):
            if indice < 5:
                nombres.append(f"fila {indice + 1}")
            elif indice < 10:
                nombres.append(f"columna {LETRAS[indice - 5]}")
            else:
                nombres.append("diagonal" if indice == 10 else "diagonal inversa")
    if _completa(ESQUINAS, grid, marcados):
        nombres.append("esquinas")
    if _completa(TODAS, grid, marcados):
        nombres.append("cartón lleno")
    return nombres


def es_bingo(carton: Carton, marcados: set[int], modo: str) -> bool:
    grid = rejilla(carton)
    if modo == MODO_CARTON_LLENO:
        return _completa(TODAS, grid, marcados)
    if modo == MODO_ESQUINAS:
        return _completa(ESQUINAS, grid, marcados)
    if modo == MODO_LINEA:
        return any(_completa(linea, grid, marcados) for linea in LINEAS) or _completa(
            ESQUINAS, grid, marcados
        )
    raise ValueError(f"Modo de juego desconocido: {modo!r}")
