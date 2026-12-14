"""Servidor HTTP: API JSON y panel web de Bingo Pirámide 777."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import threading
import time
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .cuentas import Cuentas, ErrorCuenta
from .db import BaseDatos
from .dinero import a_centimos, formatear
from .monedero import ErrorMonedero, Monedero
from .polygon import ErrorPolygon, Polygon
from .salas import ErrorSalas, GestorPartidas, Salas

RAIZ = Path(__file__).resolve().parent
ESTATICOS = RAIZ / "static"
COOKIE = "bingo_sid"
MAX_CUERPO = 64_000


class ErrorPeticion(Exception):
    def __init__(self, mensaje: str, estado: int = 400) -> None:
        super().__init__(mensaje)
        self.estado = estado


_SIN_CALCULAR = object()


class Aplicacion:
    def __init__(
        self,
        db: BaseDatos,
        cuentas: Cuentas,
        monedero: Monedero,
        salas: Salas,
        gestor: GestorPartidas,
        polygon: Polygon,
    ) -> None:
        self.db = db
        self.cuentas = cuentas
        self.monedero = monedero
        self.salas = salas
        self.gestor = gestor
        self.polygon = polygon

    @classmethod
    def crear(
        cls,
        ruta_db: str = "bingo777.db",
        api_key: str = "",
        contrato: str = "",
        admin_email: str | None = None,
        admin_clave: str | None = None,
    ) -> "Aplicacion":
        db = BaseDatos(ruta_db)
        cuentas = Cuentas(db)
        monedero = Monedero(db)
        app = cls(
            db=db,
            cuentas=cuentas,
            monedero=monedero,
            salas=Salas(db),
            gestor=GestorPartidas(db, monedero),
            polygon=Polygon(api_key, contrato),
        )
        if admin_email and not db.usuario_por_email(admin_email):
            clave = admin_clave or secrets.token_urlsafe(9)
            cuentas.registrar(admin_email, "Administración", clave, rol="admin")
            print(
                f"Cuenta de administración creada: {admin_email} / {clave}\n"
                "Guarda esa clave: no se vuelve a mostrar.",
                flush=True,
            )
        return app

    # --- vistas de datos -----------------------------------------------------

    def yo(self, usuario: dict | None) -> dict:
        if not usuario:
            return {"usuario": None, "saldo": 0}
        return {"usuario": usuario, "saldo": self.monedero.saldo(usuario["id"])}

    def monedero_datos(self, usuario: dict) -> dict:
        saldo = self.monedero.saldo(usuario["id"])
        return {
            "saldo": saldo,
            "saldo_texto": formatear(saldo),
            "movimientos": [
                {
                    "id": mov["id"],
                    "tipo": mov["tipo"],
                    "centimos": mov["centimos"],
                    "texto": formatear(mov["centimos"]),
                    "nota": mov["nota"],
                    "creado_en": mov["creado_en"],
                }
                for mov in self.monedero.movimientos(usuario["id"])
            ],
            "ingresos": [
                {**fila, "texto": formatear(fila["centimos"])}
                for fila in self.db.ingresos(usuario["id"])
            ],
            "retiros": [
                {**fila, "texto": formatear(fila["centimos"])}
                for fila in self.db.retiros(usuario["id"])
            ],
        }

    def admin_solicitudes(self) -> dict:
        return {
            "ingresos": [
                {**fila, "texto": formatear(fila["centimos"])}
                for fila in self.db.ingresos(estado="pendiente")
            ],
            "retiros": [
                {**fila, "texto": formatear(fila["centimos"])}
                for fila in self.db.retiros(estado="pendiente")
            ],
        }


RUTAS = (
    ("GET", r"^/api/health$", "health"),
    ("GET", r"^/api/yo$", "api_yo"),
    ("POST", r"^/api/registro$", "api_registro"),
    ("POST", r"^/api/entrar$", "api_entrar"),
    ("POST", r"^/api/salir$", "api_salir"),
    ("GET", r"^/api/salas$", "api_salas"),
    ("POST", r"^/api/salas$", "api_crear_sala"),
    ("GET", r"^/api/salas/(?P<slug>[a-z0-9\-]+)$", "api_sala"),
    ("GET", r"^/api/salas/(?P<slug>[a-z0-9\-]+)/estado$", "api_estado"),
    ("POST", r"^/api/salas/(?P<slug>[a-z0-9\-]+)/comprar$", "api_comprar"),
    ("POST", r"^/api/salas/(?P<slug>[a-z0-9\-]+)/bingo$", "api_bingo"),
    ("GET", r"^/api/monedero$", "api_monedero"),
    ("POST", r"^/api/monedero/ingreso$", "api_ingreso"),
    ("POST", r"^/api/monedero/retiro$", "api_retiro"),
    ("GET", r"^/api/token$", "api_token"),
    ("GET", r"^/api/admin/resumen$", "api_admin_resumen"),
    ("GET", r"^/api/admin/usuarios$", "api_admin_usuarios"),
    ("GET", r"^/api/admin/solicitudes$", "api_admin_solicitudes"),
    ("POST", r"^/api/admin/ingresos/(?P<solicitud_id>\d+)$", "api_admin_ingreso"),
    ("POST", r"^/api/admin/retiros/(?P<solicitud_id>\d+)$", "api_admin_retiro"),
)


class Manejador(BaseHTTPRequestHandler):
    app: Aplicacion
    server_version = "BingoPiramide777/1.0"
    protocol_version = "HTTP/1.1"

    # --- utilidades HTTP -----------------------------------------------------

    def _json(self, datos: dict, estado: int = 200) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        if getattr(self, "_cookie_pendiente", None):
            self.send_header("Set-Cookie", self._cookie_pendiente)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _cuerpo(self) -> dict:
        try:
            longitud = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            longitud = 0
        if longitud <= 0:
            return {}
        if longitud > MAX_CUERPO:
            raise ErrorPeticion("El cuerpo de la petición es demasiado grande.")
        crudo = self.rfile.read(longitud)
        try:
            datos = json.loads(crudo.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ErrorPeticion("El cuerpo no es JSON válido.") from exc
        if not isinstance(datos, dict):
            raise ErrorPeticion("Se esperaba un objeto JSON.")
        return datos

    def _usuario(self) -> dict | None:
        if self._usuario_cache is _SIN_CALCULAR:
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie") or "")
            except Exception:
                pass
            morsel = cookie.get(COOKIE)
            self._usuario_cache = self.app.cuentas.usuario_por_token(
                morsel.value if morsel else None
            )
        return self._usuario_cache

    def _requiere_usuario(self) -> dict:
        usuario = self._usuario()
        if not usuario:
            raise ErrorPeticion("Inicia sesión para continuar.", 401)
        return usuario

    def _requiere_admin(self) -> dict:
        usuario = self._requiere_usuario()
        if usuario["rol"] != "admin":
            raise ErrorPeticion("Solo la administración puede hacer esto.", 403)
        return usuario

    def _sesion(self, token: str, borrar: bool = False) -> None:
        if borrar:
            self._cookie_pendiente = f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        else:
            self._cookie_pendiente = (
                f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={7 * 86400}"
            )

    # --- despacho ------------------------------------------------------------

    def do_GET(self) -> None:
        self._despachar("GET")

    def do_POST(self) -> None:
        self._despachar("POST")

    def _despachar(self, metodo: str) -> None:
        self._cookie_pendiente = None
        self._usuario_cache = _SIN_CALCULAR
        parsed = urlparse(self.path)
        camino = parsed.path.rstrip("/") or "/"

        if not camino.startswith("/api/"):
            if metodo == "GET":
                return self._estatico(camino)
            return self._json({"error": "Método no permitido."}, 405)

        for verbo, patron, accion in RUTAS:
            if verbo != metodo:
                continue
            coincidencia = re.match(patron, camino)
            if not coincidencia:
                continue
            try:
                return getattr(self, accion)(coincidencia, parsed.query)
            except ErrorPeticion as exc:
                return self._json({"error": str(exc)}, exc.estado)
            except (ErrorCuenta, ErrorMonedero, ErrorSalas) as exc:
                return self._json({"error": str(exc)}, 400)
            except ErrorPolygon as exc:
                return self._json({"error": str(exc)}, 502)
            except Exception:
                traceback.print_exc()
                return self._json({"error": "Error interno del servidor."}, 500)

        return self._json({"error": "Ruta no encontrada."}, 404)

    def _estatico(self, camino: str) -> None:
        relativo = "index.html" if camino in ("/", "") else camino.lstrip("/")
        destino = (ESTATICOS / relativo).resolve()
        try:
            destino.relative_to(ESTATICOS.resolve())
        except ValueError:
            return self._json({"error": "Ruta no encontrada."}, 404)
        if not destino.is_file():
            return self._json({"error": "Ruta no encontrada."}, 404)
        tipo, _ = mimetypes.guess_type(str(destino))
        datos = destino.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", tipo or "application/octet-stream")
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(datos)

    # --- rutas ---------------------------------------------------------------

    def health(self, _m, _q) -> None:
        self._json({"estado": "ok", "version": __version__})

    def api_yo(self, _m, _q) -> None:
        self._json(self.app.yo(self._usuario()))

    def api_registro(self, _m, _q) -> None:
        datos = self._cuerpo()
        usuario = self.app.cuentas.registrar(
            datos.get("email", ""), datos.get("nombre", ""), datos.get("clave", "")
        )
        token = self.app.cuentas.crear_sesion(usuario["id"])
        self._sesion(token)
        self._json(
            {"usuario": usuario, "saldo": self.app.monedero.saldo(usuario["id"])}, 201
        )

    def api_entrar(self, _m, _q) -> None:
        datos = self._cuerpo()
        usuario = self.app.cuentas.autenticar(datos.get("email", ""), datos.get("clave", ""))
        if not usuario:
            raise ErrorPeticion("Correo o contraseña incorrectos.", 401)
        token = self.app.cuentas.crear_sesion(usuario["id"])
        self._sesion(token)
        self._json({"usuario": usuario, "saldo": self.app.monedero.saldo(usuario["id"])})

    def api_salir(self, _m, _q) -> None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie") or "")
        except Exception:
            pass
        morsel = cookie.get(COOKIE)
        self.app.cuentas.cerrar_sesion(morsel.value if morsel else None)
        self._sesion("", borrar=True)
        self._json({"ok": True})

    def api_salas(self, _m, _q) -> None:
        self._json({"salas": self.app.gestor.resumen_salas()})

    def api_crear_sala(self, _m, _q) -> None:
        usuario = self._requiere_usuario()
        datos = self._cuerpo()
        try:
            precio = a_centimos(datos.get("precio", ""))
        except ValueError as exc:
            raise ErrorPeticion("Precio inválido.") from exc
        sala = self.app.salas.crear(
            datos.get("nombre", ""), datos.get("modo", "linea"), precio, usuario["id"]
        )
        self._json({"sala": sala}, 201)

    def api_sala(self, coincidencia, _q) -> None:
        slug = coincidencia.group("slug")
        sala = self.app.salas.por_slug(slug)
        if not sala:
            raise ErrorPeticion("La sala no existe.", 404)
        self._json(
            {
                "sala": sala,
                "estado": self.app.gestor.estado(slug, (self._usuario() or {}).get("id")),
            }
        )

    def api_estado(self, coincidencia, _q) -> None:
        slug = coincidencia.group("slug")
        usuario = self._usuario()
        self._json(self.app.gestor.estado(slug, usuario["id"] if usuario else None))

    def api_comprar(self, coincidencia, _q) -> None:
        usuario = self._requiere_usuario()
        datos = self._cuerpo()
        cantidad = datos.get("cantidad", 1)
        try:
            cantidad = int(cantidad)
        except (TypeError, ValueError) as exc:
            raise ErrorPeticion("Cantidad inválida.") from exc
        resultado = self.app.gestor.comprar(coincidencia.group("slug"), usuario, cantidad)
        self._json({"ok": True, **resultado})

    def api_bingo(self, coincidencia, _q) -> None:
        usuario = self._requiere_usuario()
        self._json(self.app.gestor.reclamar(coincidencia.group("slug"), usuario["id"]))

    def api_monedero(self, _m, _q) -> None:
        usuario = self._requiere_usuario()
        self._json(self.app.monedero_datos(usuario))

    def api_ingreso(self, _m, _q) -> None:
        usuario = self._requiere_usuario()
        datos = self._cuerpo()
        try:
            centimos = a_centimos(datos.get("monto", ""))
        except ValueError as exc:
            raise ErrorPeticion("Monto inválido.") from exc
        resultado = self.app.monedero.solicitar_ingreso(
            usuario["id"],
            centimos,
            datos.get("metodo", ""),
            datos.get("referencia", ""),
        )
        self._json({"ok": True, "solicitud": resultado}, 201)

    def api_retiro(self, _m, _q) -> None:
        usuario = self._requiere_usuario()
        datos = self._cuerpo()
        try:
            centimos = a_centimos(datos.get("monto", ""))
        except ValueError as exc:
            raise ErrorPeticion("Monto inválido.") from exc
        resultado = self.app.monedero.solicitar_retiro(
            usuario["id"], centimos, datos.get("metodo", ""), datos.get("destino", "")
        )
        self._json({"ok": True, "solicitud": resultado}, 201)

    def api_token(self, _m, _q) -> None:
        self._json({"token": self.app.polygon.info()})

    def api_admin_resumen(self, _m, _q) -> None:
        self._requiere_admin()
        self._json({"resumen": self.app.db.resumen()})

    def api_admin_usuarios(self, _m, _q) -> None:
        self._requiere_admin()
        self._json({"usuarios": self.app.db.listar_usuarios()})

    def api_admin_solicitudes(self, _m, _q) -> None:
        self._requiere_admin()
        self._json(self.app.admin_solicitudes())

    def api_admin_ingreso(self, coincidencia, _q) -> None:
        admin = self._requiere_admin()
        datos = self._cuerpo()
        aprobar = datos.get("accion") == "aprobar"
        resultado = self.app.monedero.resolver_ingreso(
            int(coincidencia.group("solicitud_id")), aprobar, admin["id"]
        )
        self._json({"ok": True, "solicitud": resultado})

    def api_admin_retiro(self, coincidencia, _q) -> None:
        admin = self._requiere_admin()
        datos = self._cuerpo()
        aprobar = datos.get("accion") == "aprobar"
        resultado = self.app.monedero.resolver_retiro(
            int(coincidencia.group("solicitud_id")), aprobar, admin["id"]
        )
        self._json({"ok": True, "solicitud": resultado})

    def log_message(self, formato: str, *args) -> None:
        if os.getenv("BINGO_LOG", "").lower() in ("1", "true", "si", "sí"):
            super().log_message(formato, *args)


def _bucle(app: Aplicacion) -> None:
    while True:
        try:
            app.gestor.avanzar()
        except Exception:
            traceback.print_exc()
        time.sleep(0.25)


def crear_servidor(
    app: Aplicacion, host: str = "0.0.0.0", puerto: int = 8000
) -> ThreadingHTTPServer:
    manejador = type("ManejadorApp", (Manejador,), {"app": app})
    servidor = ThreadingHTTPServer((host, puerto), manejador)
    servidor.daemon_threads = True
    threading.Thread(target=_bucle, args=(app,), daemon=True).start()
    return servidor


def main() -> None:
    puerto = int(os.getenv("PORT", "8000"))
    app = Aplicacion.crear(
        ruta_db=os.getenv("BINGO_DB", "bingo777.db"),
        api_key=os.getenv("POLYGONSCAN_API_KEY", ""),
        contrato=os.getenv("POLYGON_CONTRATO", ""),
        admin_email=os.getenv("BINGO_ADMIN_EMAIL", "bingopiramide777@gmail.com"),
        admin_clave=os.getenv("BINGO_ADMIN_CLAVE", ""),
    )
    servidor = crear_servidor(app, "0.0.0.0", puerto)
    print(f"Bingo Pirámide 777 en http://localhost:{puerto}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
