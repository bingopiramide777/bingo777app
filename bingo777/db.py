"""Almacén SQLite: usuarios, sesiones, monedero, salas y partidas."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre TEXT NOT NULL,
    clave_hash TEXT NOT NULL,
    sal TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'jugador',
    creado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sesiones (
    token TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    centimos INTEGER NOT NULL,
    nota TEXT NOT NULL DEFAULT '',
    creado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mov_usuario ON movimientos(usuario_id);

CREATE TABLE IF NOT EXISTS ingresos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    centimos INTEGER NOT NULL,
    metodo TEXT NOT NULL,
    referencia TEXT NOT NULL DEFAULT '',
    estado TEXT NOT NULL DEFAULT 'pendiente',
    creado_en TEXT NOT NULL,
    resuelto_en TEXT,
    resuelto_por INTEGER
);

CREATE TABLE IF NOT EXISTS retiros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    centimos INTEGER NOT NULL,
    metodo TEXT NOT NULL,
    destino TEXT NOT NULL DEFAULT '',
    estado TEXT NOT NULL DEFAULT 'pendiente',
    creado_en TEXT NOT NULL,
    resuelto_en TEXT,
    resuelto_por INTEGER
);

CREATE TABLE IF NOT EXISTS salas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    modo TEXT NOT NULL,
    precio_cents INTEGER NOT NULL,
    anfitrion_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creada_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala_id INTEGER NOT NULL REFERENCES salas(id) ON DELETE CASCADE,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    carton TEXT NOT NULL,
    precio_cents INTEGER NOT NULL,
    partida_id INTEGER,
    creado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS partidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sala_id INTEGER NOT NULL REFERENCES salas(id) ON DELETE CASCADE,
    ganador_id INTEGER,
    ticket_id INTEGER,
    bote_cents INTEGER NOT NULL,
    premio_cents INTEGER NOT NULL,
    anfitrion_cents INTEGER NOT NULL,
    app_cents INTEGER NOT NULL,
    bolas TEXT NOT NULL,
    creado_en TEXT NOT NULL
);
"""

SALAS_CASA = (
    {"slug": "dubai", "nombre": "Dubai", "modo": "linea", "precio_cents": 500},
    {"slug": "roma", "nombre": "Roma", "modo": "esquinas", "precio_cents": 1000},
    {"slug": "estelar", "nombre": "Estelar", "modo": "carton_lleno", "precio_cents": 2000},
)


def ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BaseDatos:
    def __init__(self, ruta: str | Path = "bingo777.db") -> None:
        self.ruta = str(ruta)
        self._lock = threading.RLock()
        with self.conexion() as con:
            con.executescript(ESQUEMA)
            self._sembrar(con)

    @contextmanager
    def conexion(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.ruta, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _sembrar(self, con: sqlite3.Connection) -> None:
        for sala in SALAS_CASA:
            con.execute(
                "INSERT OR IGNORE INTO salas (slug, nombre, modo, precio_cents, anfitrion_id, creada_en)"
                " VALUES (?, ?, ?, ?, NULL, ?)",
                (sala["slug"], sala["nombre"], sala["modo"], sala["precio_cents"], ahora_iso()),
            )

    # --- usuarios y sesiones -------------------------------------------------

    def crear_usuario(self, email: str, nombre: str, clave_hash: str, sal: str, rol: str = "jugador") -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO usuarios (email, nombre, clave_hash, sal, rol, creado_en)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (email, nombre, clave_hash, sal, rol, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def usuario_por_email(self, email: str) -> dict[str, Any] | None:
        with self.conexion() as con:
            fila = con.execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()
        return dict(fila) if fila else None

    def usuario_por_id(self, usuario_id: int) -> dict[str, Any] | None:
        with self.conexion() as con:
            fila = con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        return dict(fila) if fila else None

    def listar_usuarios(self, limite: int = 100) -> list[dict[str, Any]]:
        with self.conexion() as con:
            filas = con.execute(
                "SELECT id, email, nombre, rol, creado_en FROM usuarios ORDER BY id DESC LIMIT ?",
                (limite,),
            ).fetchall()
        return [dict(fila) for fila in filas]

    def crear_sesion(self, token: str, usuario_id: int, expira_en: str) -> None:
        with self._lock, self.conexion() as con:
            con.execute(
                "INSERT INTO sesiones (token, usuario_id, expira_en) VALUES (?, ?, ?)",
                (token, usuario_id, expira_en),
            )

    def usuario_por_token(self, token: str) -> dict[str, Any] | None:
        with self.conexion() as con:
            fila = con.execute(
                "SELECT u.* FROM sesiones s JOIN usuarios u ON u.id = s.usuario_id"
                " WHERE s.token = ? AND s.expira_en > ?",
                (token, ahora_iso()),
            ).fetchone()
        return dict(fila) if fila else None

    def borrar_sesion(self, token: str) -> None:
        with self._lock, self.conexion() as con:
            con.execute("DELETE FROM sesiones WHERE token = ?", (token,))

    # --- monedero ------------------------------------------------------------

    def saldo(self, usuario_id: int) -> int:
        with self.conexion() as con:
            fila = con.execute(
                "SELECT COALESCE(SUM(centimos), 0) AS saldo FROM movimientos WHERE usuario_id = ?",
                (usuario_id,),
            ).fetchone()
        return int(fila["saldo"])

    def movimiento(self, usuario_id: int, tipo: str, centimos: int, nota: str = "") -> int:
        if centimos == 0:
            raise ValueError("El movimiento no puede ser de cero céntimos.")
        with self._lock, self.conexion() as con:
            fila = con.execute(
                "SELECT COALESCE(SUM(centimos), 0) AS saldo FROM movimientos WHERE usuario_id = ?",
                (usuario_id,),
            ).fetchone()
            if int(fila["saldo"]) + centimos < 0:
                raise ValueError("Saldo insuficiente.")
            cursor = con.execute(
                "INSERT INTO movimientos (usuario_id, tipo, centimos, nota, creado_en)"
                " VALUES (?, ?, ?, ?, ?)",
                (usuario_id, tipo, centimos, nota, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def movimientos(self, usuario_id: int, limite: int = 50) -> list[dict[str, Any]]:
        with self.conexion() as con:
            filas = con.execute(
                "SELECT * FROM movimientos WHERE usuario_id = ? ORDER BY id DESC LIMIT ?",
                (usuario_id, limite),
            ).fetchall()
        return [dict(fila) for fila in filas]

    # --- ingresos y retiros --------------------------------------------------

    def crear_ingreso(self, usuario_id: int, centimos: int, metodo: str, referencia: str) -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO ingresos (usuario_id, centimos, metodo, referencia, estado, creado_en)"
                " VALUES (?, ?, ?, ?, 'pendiente', ?)",
                (usuario_id, centimos, metodo, referencia, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def crear_retiro(self, usuario_id: int, centimos: int, metodo: str, destino: str) -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO retiros (usuario_id, centimos, metodo, destino, estado, creado_en)"
                " VALUES (?, ?, ?, ?, 'pendiente', ?)",
                (usuario_id, centimos, metodo, destino, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def ingresos(self, usuario_id: int | None = None, estado: str | None = None) -> list[dict[str, Any]]:
        return self._solicitudes("ingresos", usuario_id, estado)

    def retiros(self, usuario_id: int | None = None, estado: str | None = None) -> list[dict[str, Any]]:
        return self._solicitudes("retiros", usuario_id, estado)

    def _solicitudes(
        self, tabla: str, usuario_id: int | None, estado: str | None
    ) -> list[dict[str, Any]]:
        consulta = f"SELECT s.*, u.nombre AS usuario FROM {tabla} s JOIN usuarios u ON u.id = s.usuario_id"
        condiciones: list[str] = []
        parametros: list[Any] = []
        if usuario_id is not None:
            condiciones.append("s.usuario_id = ?")
            parametros.append(usuario_id)
        if estado is not None:
            condiciones.append("s.estado = ?")
            parametros.append(estado)
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        consulta += " ORDER BY s.id DESC"
        with self.conexion() as con:
            filas = con.execute(consulta, parametros).fetchall()
        return [dict(fila) for fila in filas]

    def resolver_solicitud(self, tabla: str, solicitud_id: int, estado: str, admin_id: int) -> dict[str, Any] | None:
        with self._lock, self.conexion() as con:
            fila = con.execute(f"SELECT * FROM {tabla} WHERE id = ?", (solicitud_id,)).fetchone()
            if fila is None or fila["estado"] != "pendiente":
                return None
            con.execute(
                f"UPDATE {tabla} SET estado = ?, resuelto_en = ?, resuelto_por = ? WHERE id = ?",
                (estado, ahora_iso(), admin_id, solicitud_id),
            )
            return dict(fila)

    # --- salas y tickets -----------------------------------------------------

    def salas(self) -> list[dict[str, Any]]:
        with self.conexion() as con:
            filas = con.execute(
                "SELECT s.*, u.nombre AS anfitrion FROM salas s"
                " LEFT JOIN usuarios u ON u.id = s.anfitrion_id ORDER BY s.anfitrion_id IS NOT NULL, s.id"
            ).fetchall()
        return [dict(fila) for fila in filas]

    def sala_por_slug(self, slug: str) -> dict[str, Any] | None:
        with self.conexion() as con:
            fila = con.execute(
                "SELECT s.*, u.nombre AS anfitrion FROM salas s"
                " LEFT JOIN usuarios u ON u.id = s.anfitrion_id WHERE s.slug = ?",
                (slug,),
            ).fetchone()
        return dict(fila) if fila else None

    def crear_sala(self, slug: str, nombre: str, modo: str, precio_cents: int, anfitrion_id: int) -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO salas (slug, nombre, modo, precio_cents, anfitrion_id, creada_en)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (slug, nombre, modo, precio_cents, anfitrion_id, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def crear_ticket(self, sala_id: int, usuario_id: int, carton_json: str, precio_cents: int) -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO tickets (sala_id, usuario_id, carton, precio_cents, creado_en)"
                " VALUES (?, ?, ?, ?, ?)",
                (sala_id, usuario_id, carton_json, precio_cents, ahora_iso()),
            )
            return int(cursor.lastrowid)

    def registrar_partida(
        self,
        sala_id: int,
        ganador_id: int | None,
        ticket_id: int | None,
        bote_cents: int,
        premio_cents: int,
        anfitrion_cents: int,
        app_cents: int,
        bolas_json: str,
        tickets: list[int],
    ) -> int:
        with self._lock, self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO partidas (sala_id, ganador_id, ticket_id, bote_cents, premio_cents,"
                " anfitrion_cents, app_cents, bolas, creado_en) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sala_id,
                    ganador_id,
                    ticket_id,
                    bote_cents,
                    premio_cents,
                    anfitrion_cents,
                    app_cents,
                    bolas_json,
                    ahora_iso(),
                ),
            )
            partida_id = int(cursor.lastrowid)
            for ticket in tickets:
                con.execute("UPDATE tickets SET partida_id = ? WHERE id = ?", (partida_id, ticket))
            return partida_id

    # --- resumen -------------------------------------------------------------

    def resumen(self) -> dict[str, Any]:
        with self.conexion() as con:
            def uno(sql: str, parametros: tuple = ()) -> Any:
                return con.execute(sql, parametros).fetchone()[0]

            return {
                "usuarios": uno("SELECT COUNT(*) FROM usuarios"),
                "salas": uno("SELECT COUNT(*) FROM salas"),
                "tickets": uno("SELECT COUNT(*) FROM tickets"),
                "partidas": uno("SELECT COUNT(*) FROM partidas"),
                "botes_cents": uno("SELECT COALESCE(SUM(bote_cents), 0) FROM partidas"),
                "premios_cents": uno("SELECT COALESCE(SUM(premio_cents), 0) FROM partidas"),
                "app_cents": uno("SELECT COALESCE(SUM(app_cents), 0) FROM partidas"),
                "ingresos_pendientes": uno("SELECT COUNT(*) FROM ingresos WHERE estado = 'pendiente'"),
                "retiros_pendientes": uno("SELECT COUNT(*) FROM retiros WHERE estado = 'pendiente'"),
            }
