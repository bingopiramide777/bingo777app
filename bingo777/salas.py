"""Salas de bingo y gestor de partidas."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
import unicodedata

from .db import BaseDatos
from .dinero import repartir
from .juego.cartones import nuevo_carton
from .juego.partida import (
    FASE_CERRADA,
    FASE_ESPERA,
    FASE_JUEGO,
    FASE_TERMINADA,
    Boleto,
    Partida,
)
from .juego.patrones import MODOS
from .monedero import Monedero

MAX_CARTONES_POR_COMPRA = 5
MAX_CARTONES_POR_JUGADOR = 10
PRECIO_MINIMO_CENTS = 100
PRECIO_MAXIMO_CENTS = 50_000


class ErrorSalas(ValueError):
    """Operación de sala inválida."""


def _slug(nombre: str) -> str:
    normalizado = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", normalizado.lower()).strip("-") or "sala"
    return f"{base[:24]}-{secrets.token_hex(3)}"


class Salas:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db

    def listar(self) -> list[dict]:
        return self.db.salas()

    def por_slug(self, slug: str) -> dict | None:
        return self.db.sala_por_slug(slug)

    def crear(self, nombre: str, modo: str, precio_cents: int, anfitrion_id: int) -> dict:
        nombre = (nombre or "").strip()
        if not 3 <= len(nombre) <= 30:
            raise ErrorSalas("El nombre de la sala debe tener entre 3 y 30 caracteres.")
        if modo not in MODOS:
            raise ErrorSalas("Modo de juego no válido.")
        if not PRECIO_MINIMO_CENTS <= precio_cents <= PRECIO_MAXIMO_CENTS:
            raise ErrorSalas("El cartón debe costar entre Bs 1,00 y Bs 500,00.")
        slug = _slug(nombre)
        self.db.crear_sala(slug, nombre, modo, precio_cents, anfitrion_id)
        sala = self.db.sala_por_slug(slug)
        assert sala is not None
        return sala


class GestorPartidas:
    def __init__(self, db: BaseDatos, monedero: Monedero, rng=None) -> None:
        self.db = db
        self.monedero = monedero
        self._rng = rng
        self._partidas: dict[str, Partida] = {}
        self._lock = threading.RLock()

    def _sala(self, slug: str) -> dict:
        sala = self.db.sala_por_slug(slug)
        if sala is None:
            raise ErrorSalas("La sala no existe.")
        return sala

    def resumen_salas(self) -> list[dict]:
        with self._lock:
            salas = []
            for sala in self.db.salas():
                partida = self._partidas.get(sala["slug"])
                salas.append(
                    {
                        "slug": sala["slug"],
                        "nombre": sala["nombre"],
                        "modo": sala["modo"],
                        "precio_cents": sala["precio_cents"],
                        "anfitrion": sala["anfitrion"],
                        "fase": partida.fase if partida else "sin_partida",
                        "jugadores": len({boleto.user_id for boleto in partida.boletos})
                        if partida
                        else 0,
                        "bote_cents": partida.bote_cents if partida else 0,
                    }
                )
            return salas

    def comprar(self, slug: str, usuario: dict, cantidad: int) -> dict:
        if not isinstance(cantidad, int) or not 1 <= cantidad <= MAX_CARTONES_POR_COMPRA:
            raise ErrorSalas(f"Puedes comprar entre 1 y {MAX_CARTONES_POR_COMPRA} cartones.")
        sala = self._sala(slug)

        with self._lock:
            partida = self._partidas.get(slug)
            if partida is not None and partida.fase == FASE_JUEGO:
                raise ErrorSalas("La partida ya empezó. Espera a la siguiente.")
            if partida is None or partida.fase in (FASE_TERMINADA, FASE_CERRADA):
                partida = Partida(sala, [], rng=self._rng)
                self._partidas[slug] = partida

            ya_tiene = sum(1 for boleto in partida.boletos if boleto.user_id == usuario["id"])
            if ya_tiene + cantidad > MAX_CARTONES_POR_JUGADOR:
                raise ErrorSalas(
                    f"No puedes tener más de {MAX_CARTONES_POR_JUGADOR} cartones en una partida."
                )

            total = sala["precio_cents"] * cantidad
            self.monedero.cobrar(usuario["id"], total, f"{cantidad} cartón(es) · sala {sala['nombre']}")

            tickets: list[int] = []
            try:
                for _ in range(cantidad):
                    carton = nuevo_carton(self._rng)
                    ticket_id = self.db.crear_ticket(
                        sala["id"], usuario["id"], json.dumps(carton), sala["precio_cents"]
                    )
                    partida.agregar(
                        Boleto(
                            ticket_id=ticket_id,
                            user_id=usuario["id"],
                            nombre=usuario["nombre"],
                            carton=carton,
                            precio_cents=sala["precio_cents"],
                        )
                    )
                    tickets.append(ticket_id)
            except Exception:
                self.monedero.abonar(
                    usuario["id"], total, "reembolso", "Reembolso por error al comprar cartones"
                )
                raise

            return {
                "tickets": tickets,
                "saldo": self.monedero.saldo(usuario["id"]),
                "estado": self._estado(partida, sala, usuario["id"]),
            }

    def estado(self, slug: str, usuario_id: int | None) -> dict:
        sala = self._sala(slug)
        with self._lock:
            partida = self._partidas.get(slug)
            if partida is None:
                return {
                    "sala": slug,
                    "sala_info": sala,
                    "fase": "sin_partida",
                    "segundos": 0,
                    "bolas": [],
                    "ultima_bola": None,
                    "bombo_restante": 75,
                    "bote_cents": 0,
                    "reparto": repartir(0, con_anfitrion=sala.get("anfitrion_id") is not None),
                    "jugadores": [],
                    "mis_cartones": [],
                    "resultado": None,
                    "cantadas_falsas": 0,
                }
            return self._estado(partida, sala, usuario_id)

    def _estado(self, partida: Partida, sala: dict, usuario_id: int | None) -> dict:
        estado = partida.estado(usuario_id)
        estado["sala_info"] = sala
        return estado

    def reclamar(self, slug: str, usuario_id: int) -> dict:
        with self._lock:
            partida = self._partidas.get(slug)
            if partida is None:
                raise ErrorSalas("No hay una partida en curso en esta sala.")
            ok, mensaje = partida.reclamar(usuario_id)
            if ok:
                self._pagar(partida)
            return {
                "ok": ok,
                "mensaje": mensaje,
                "resultado": partida.resultado,
                "saldo": self.monedero.saldo(usuario_id),
            }

    def avanzar(self) -> None:
        ahora = time.monotonic()
        with self._lock:
            for slug, partida in list(self._partidas.items()):
                partida.avanzar(ahora)
                if partida.fase == FASE_TERMINADA and not partida.pagada:
                    self._pagar(partida)
                if partida.fase == FASE_CERRADA:
                    del self._partidas[slug]

    def _pagar(self, partida: Partida) -> None:
        if partida.pagada or not partida.resultado:
            return
        resultado = partida.resultado
        if not resultado.get("sin_ganador"):
            self.monedero.abonar(
                resultado["ganador_id"],
                resultado["premio"],
                "premio",
                f"Bingo · sala {partida.sala['nombre']}",
            )
            if resultado["anfitrion"] and partida.sala.get("anfitrion_id"):
                self.monedero.abonar(
                    partida.sala["anfitrion_id"],
                    resultado["anfitrion"],
                    "comision",
                    f"Comisión de anfitrión · sala {partida.sala['nombre']}",
                )
        self.db.registrar_partida(
            sala_id=partida.sala["id"],
            ganador_id=resultado.get("ganador_id"),
            ticket_id=resultado.get("ticket_id"),
            bote_cents=resultado.get("bote", partida.bote_cents),
            premio_cents=resultado.get("premio", 0),
            anfitrion_cents=resultado.get("anfitrion", 0),
            app_cents=resultado.get("app", partida.bote_cents),
            bolas_json=json.dumps(partida.bolas),
            tickets=[boleto.ticket_id for boleto in partida.boletos],
        )
        partida.pagada = True
