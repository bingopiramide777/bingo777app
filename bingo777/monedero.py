"""Monedero en céntimos: saldo, movimientos, ingresos y retiros."""

from __future__ import annotations

from .db import BaseDatos

METODOS = ("pago_movil", "transferencia", "usdt")
MINIMO_CENTS = 100
MAXIMO_INGRESO_CENTS = 1_000_000


class ErrorMonedero(ValueError):
    """Operación de monedero inválida."""


class Monedero:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db

    def saldo(self, usuario_id: int) -> int:
        return self.db.saldo(usuario_id)

    def movimientos(self, usuario_id: int, limite: int = 50) -> list[dict]:
        return self.db.movimientos(usuario_id, limite)

    def cobrar(self, usuario_id: int, centimos: int, nota: str) -> None:
        if centimos <= 0:
            raise ErrorMonedero("El importe debe ser mayor que cero.")
        try:
            self.db.movimiento(usuario_id, "compra", -centimos, nota)
        except ValueError as exc:
            raise ErrorMonedero(str(exc)) from exc

    def abonar(self, usuario_id: int, centimos: int, tipo: str, nota: str) -> None:
        if centimos <= 0:
            raise ErrorMonedero("El importe debe ser mayor que cero.")
        self.db.movimiento(usuario_id, tipo, centimos, nota)

    def solicitar_ingreso(
        self, usuario_id: int, centimos: int, metodo: str, referencia: str
    ) -> dict:
        if metodo not in METODOS:
            raise ErrorMonedero("Método de pago no válido.")
        if centimos < MINIMO_CENTS:
            raise ErrorMonedero("El ingreso mínimo es Bs 1,00.")
        if centimos > MAXIMO_INGRESO_CENTS:
            raise ErrorMonedero("El ingreso máximo por solicitud es Bs 10.000,00.")
        if not (referencia or "").strip():
            raise ErrorMonedero("Escribe la referencia del pago.")
        solicitud_id = self.db.crear_ingreso(usuario_id, centimos, metodo, referencia.strip())
        return {"id": solicitud_id, "estado": "pendiente"}

    def solicitar_retiro(
        self, usuario_id: int, centimos: int, metodo: str, destino: str
    ) -> dict:
        if metodo not in METODOS:
            raise ErrorMonedero("Método de pago no válido.")
        if centimos < MINIMO_CENTS:
            raise ErrorMonedero("El retiro mínimo es Bs 1,00.")
        if not (destino or "").strip():
            raise ErrorMonedero("Escribe el destino del retiro.")
        if self.saldo(usuario_id) < centimos:
            raise ErrorMonedero("Saldo insuficiente para ese retiro.")
        solicitud_id = self.db.crear_retiro(usuario_id, centimos, metodo, destino.strip())
        return {"id": solicitud_id, "estado": "pendiente"}

    def resolver_ingreso(self, solicitud_id: int, aprobar: bool, admin_id: int) -> dict:
        estado = "aprobado" if aprobar else "rechazado"
        solicitud = self.db.resolver_solicitud("ingresos", solicitud_id, estado, admin_id)
        if solicitud is None:
            raise ErrorMonedero("La solicitud no existe o ya fue resuelta.")
        if aprobar:
            self.db.movimiento(
                solicitud["usuario_id"],
                "ingreso",
                solicitud["centimos"],
                f"Ingreso {solicitud['metodo']} · {solicitud['referencia']}",
            )
        return {"id": solicitud_id, "estado": estado}

    def resolver_retiro(self, solicitud_id: int, aprobar: bool, admin_id: int) -> dict:
        estado = "aprobado" if aprobar else "rechazado"
        solicitud = self.db.resolver_solicitud("retiros", solicitud_id, estado, admin_id)
        if solicitud is None:
            raise ErrorMonedero("La solicitud no existe o ya fue resuelta.")
        if aprobar:
            try:
                self.db.movimiento(
                    solicitud["usuario_id"],
                    "retiro",
                    -solicitud["centimos"],
                    f"Retiro {solicitud['metodo']} · {solicitud['destino']}",
                )
            except ValueError as exc:
                raise ErrorMonedero("El jugador ya no tiene saldo suficiente.") from exc
        return {"id": solicitud_id, "estado": estado}
