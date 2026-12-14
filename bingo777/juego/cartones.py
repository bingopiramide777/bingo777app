"""Cartones de 5x5 con columnas B-I-N-G-O y centro libre."""

from __future__ import annotations

import random
from typing import Any

COLUMNAS = (("B", 1, 15), ("I", 16, 30), ("N", 31, 45), ("G", 46, 60), ("O", 61, 75))
LETRAS = tuple(columna[0] for columna in COLUMNAS)
FILAS = 5
LIBRE = (2, 2)

Carton = dict[str, list[int | None]]


def nuevo_carton(rng: random.Random | None = None) -> Carton:
    rng = rng or random.SystemRandom()
    carton: Carton = {}
    for letra, minimo, maximo in COLUMNAS:
        numeros = rng.sample(range(minimo, maximo + 1), FILAS)
        if letra == "N":
            numeros[2] = None
        carton[letra] = numeros
    return carton


def numeros(carton: Carton) -> list[int]:
    return [numero for columna in carton.values() for numero in columna if numero is not None]


def rejilla(carton: Carton) -> list[list[int | None]]:
    return [[carton[letra][fila] for letra in LETRAS] for fila in range(FILAS)]


def letra_de(numero: int) -> str:
    for letra, minimo, maximo in COLUMNAS:
        if minimo <= numero <= maximo:
            return letra
    raise ValueError(f"Número fuera del bombo: {numero}")


def carton_valido(carton: Any) -> bool:
    if not isinstance(carton, dict) or set(carton) != set(LETRAS):
        return False
    for letra, minimo, maximo in COLUMNAS:
        columna = carton[letra]
        if not isinstance(columna, list) or len(columna) != FILAS:
            return False
        presentes = [numero for numero in columna if numero is not None]
        if len(presentes) != (4 if letra == "N" else 5):
            return False
        if any(not isinstance(numero, int) or not minimo <= numero <= maximo for numero in presentes):
            return False
        if len(set(presentes)) != len(presentes):
            return False
    if carton["N"][2] is not None:
        return False
    todos = numeros(carton)
    return len(todos) == 24 and len(set(todos)) == 24
