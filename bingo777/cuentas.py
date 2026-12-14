"""Cuentas de jugador: registro, acceso y sesiones."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from .db import BaseDatos, ahora_iso

ITERACIONES = 200_000
DIAS_SESION = 7
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErrorCuenta(ValueError):
    """Datos de cuenta inválidos."""


def hash_clave(clave: str, sal: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), ITERACIONES).hex()


def _publico(usuario: dict) -> dict:
    return {
        "id": usuario["id"],
        "email": usuario["email"],
        "nombre": usuario["nombre"],
        "rol": usuario["rol"],
        "creado_en": usuario["creado_en"],
    }


class Cuentas:
    def __init__(self, db: BaseDatos) -> None:
        self.db = db

    def registrar(self, email: str, nombre: str, clave: str, rol: str = "jugador") -> dict:
        email = (email or "").strip().lower()
        nombre = (nombre or "").strip()
        if not EMAIL_RE.match(email):
            raise ErrorCuenta("Escribe un correo válido.")
        if not 2 <= len(nombre) <= 40:
            raise ErrorCuenta("El nombre debe tener entre 2 y 40 caracteres.")
        if len(clave or "") < 8:
            raise ErrorCuenta("La contraseña debe tener al menos 8 caracteres.")
        if self.db.usuario_por_email(email):
            raise ErrorCuenta("Ese correo ya tiene una cuenta.")

        sal = secrets.token_hex(16)
        usuario_id = self.db.crear_usuario(email, nombre, hash_clave(clave, sal), sal, rol)
        usuario = self.db.usuario_por_id(usuario_id)
        assert usuario is not None
        return _publico(usuario)

    def autenticar(self, email: str, clave: str) -> dict | None:
        usuario = self.db.usuario_por_email((email or "").strip().lower())
        if not usuario:
            return None
        calculado = hash_clave(clave or "", usuario["sal"])
        if not secrets.compare_digest(calculado, usuario["clave_hash"]):
            return None
        return _publico(usuario)

    def crear_sesion(self, usuario_id: int) -> str:
        token = secrets.token_urlsafe(32)
        expira = datetime.now(timezone.utc) + timedelta(days=DIAS_SESION)
        self.db.crear_sesion(token, usuario_id, expira.isoformat(timespec="seconds"))
        return token

    def usuario_por_token(self, token: str | None) -> dict | None:
        if not token:
            return None
        usuario = self.db.usuario_por_token(token)
        return _publico(usuario) if usuario else None

    def cerrar_sesion(self, token: str | None) -> None:
        if token:
            self.db.borrar_sesion(token)
