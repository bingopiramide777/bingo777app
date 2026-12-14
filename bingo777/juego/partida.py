"""Motor de partidas: espera, sorteo y cantadas comprobadas."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from ..dinero import repartir
from .bombo import Bombo
from .cartones import Carton, numeros
from .patrones import es_bingo, patrones_cumplidos

ESPERA_SEGUNDOS = float(os.getenv("BINGO_ESPERA", "20"))
SORTEO_SEGUNDOS = float(os.getenv("BINGO_SORTEO", "3"))
CIERRE_SEGUNDOS = float(os.getenv("BINGO_CIERRE", "8"))

FASE_ESPERA = "esperando"
FASE_JUEGO = "jugando"
FASE_TERMINADA = "terminada"
FASE_CERRADA = "cerrada"


@dataclass(frozen=True)
class Boleto:
    ticket_id: int
    user_id: int
    nombre: str
    carton: Carton
    precio_cents: int


class Partida:
    def __init__(
        self,
        sala: dict,
        boletos: list[Boleto],
        rng=None,
        ahora: float | None = None,
    ) -> None:
        self.sala = sala
        self.boletos = list(boletos)
        self.bombo = Bombo(rng)
        self.bolas: list[int] = []
        self.fase = FASE_ESPERA
        self.creada = ahora if ahora is not None else time.monotonic()
        self.fin: float | None = None
        self.resultado: dict | None = None
        self.pagada = False
        self.cantadas_falsas = 0
        self._proximo_sorteo = 0.0

    @property
    def bote_cents(self) -> int:
        return sum(boleto.precio_cents for boleto in self.boletos)

    @property
    def reparto(self) -> dict[str, int]:
        return repartir(self.bote_cents, con_anfitrion=self.sala.get("anfitrion_id") is not None)

    def agregar(self, boleto: Boleto) -> bool:
        if self.fase != FASE_ESPERA:
            return False
        self.boletos.append(boleto)
        return True

    def avanzar(self, ahora: float | None = None) -> None:
        ahora = ahora if ahora is not None else time.monotonic()
        if self.fase == FASE_ESPERA:
            if ahora >= self.creada + ESPERA_SEGUNDOS:
                self.fase = FASE_JUEGO
                self._proximo_sorteo = ahora
            return
        if self.fase == FASE_JUEGO:
            if ahora >= self._proximo_sorteo:
                self._proximo_sorteo = ahora + SORTEO_SEGUNDOS
                bola = self.bombo.sacar()
                if bola is None:
                    self._cerrar_por_agotamiento(ahora)
                else:
                    self.bolas.append(bola)
            return
        if self.fase == FASE_TERMINADA and self.fin is not None:
            if ahora >= self.fin + CIERRE_SEGUNDOS:
                self.fase = FASE_CERRADA

    def reclamar(self, user_id: int, ahora: float | None = None) -> tuple[bool, str]:
        if self.fase != FASE_JUEGO:
            return False, "La partida no está en juego."
        marcados = set(self.bolas)
        for boleto in self.boletos:
            if boleto.user_id != user_id:
                continue
            if es_bingo(boleto.carton, marcados, self.sala["modo"]):
                self._terminar(boleto, ahora)
                return True, "¡Bingo válido! El premio se abonó en tu monedero."
        self.cantadas_falsas += 1
        return False, "Cantada rechazada: ese cartón no completa el patrón."

    def _cerrar_por_agotamiento(self, ahora: float | None) -> None:
        marcados = set(self.bolas)
        for boleto in self.boletos:
            if es_bingo(boleto.carton, marcados, self.sala["modo"]):
                self._terminar(boleto, ahora)
                return
        self.fase = FASE_TERMINADA
        self.fin = ahora if ahora is not None else time.monotonic()
        self.resultado = {
            "sin_ganador": True,
            "bote": self.bote_cents,
            "premio": 0,
            "anfitrion": 0,
            "app": self.bote_cents,
        }

    def _terminar(self, boleto: Boleto, ahora: float | None) -> None:
        reparto = self.reparto
        self.fase = FASE_TERMINADA
        self.fin = ahora if ahora is not None else time.monotonic()
        self.resultado = {
            "sin_ganador": False,
            "ganador_id": boleto.user_id,
            "ganador": boleto.nombre,
            "ticket_id": boleto.ticket_id,
            "carton": boleto.carton,
            "bote": self.bote_cents,
            "premio": reparto["premio"],
            "anfitrion": reparto["anfitrion"],
            "app": reparto["app"],
            "patrones": patrones_cumplidos(boleto.carton, set(self.bolas)),
        }

    def estado(self, user_id: int | None = None, ahora: float | None = None) -> dict:
        ahora = ahora if ahora is not None else time.monotonic()
        if self.fase == FASE_ESPERA:
            segundos = max(0, int(round(self.creada + ESPERA_SEGUNDOS - ahora)))
        elif self.fase == FASE_JUEGO:
            segundos = max(0, int(round(self._proximo_sorteo - ahora)))
        elif self.fin is not None:
            segundos = max(0, int(round(self.fin + CIERRE_SEGUNDOS - ahora)))
        else:
            segundos = 0

        marcados = set(self.bolas)
        mis_cartones = []
        for boleto in self.boletos:
            if boleto.user_id != user_id:
                continue
            mis_cartones.append(
                {
                    "ticket_id": boleto.ticket_id,
                    "carton": boleto.carton,
                    "marcados": sorted(set(numeros(boleto.carton)) & marcados),
                    "bingo": self.fase == FASE_JUEGO
                    and es_bingo(boleto.carton, marcados, self.sala["modo"]),
                }
            )

        jugadores: dict[int, dict] = {}
        for boleto in self.boletos:
            jugador = jugadores.setdefault(
                boleto.user_id,
                {"user_id": boleto.user_id, "nombre": boleto.nombre, "cartones": 0},
            )
            jugador["cartones"] += 1

        return {
            "sala": self.sala["slug"],
            "fase": self.fase,
            "segundos": segundos,
            "bolas": self.bolas,
            "ultima_bola": self.bolas[-1] if self.bolas else None,
            "bombo_restante": self.bombo.restantes,
            "bote_cents": self.bote_cents,
            "reparto": self.reparto,
            "jugadores": list(jugadores.values()),
            "mis_cartones": mis_cartones,
            "resultado": self.resultado,
            "cantadas_falsas": self.cantadas_falsas,
        }
