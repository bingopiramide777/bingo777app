"""Bombo de 75 bolas sin repetición."""

from __future__ import annotations

import random


class Bombo:
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.SystemRandom()
        self._bolas = list(range(1, 76))
        self._rng.shuffle(self._bolas)

    @property
    def restantes(self) -> int:
        return len(self._bolas)

    def sacar(self) -> int | None:
        if not self._bolas:
            return None
        return self._bolas.pop()
