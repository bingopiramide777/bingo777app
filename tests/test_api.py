import http.client
import json
import threading
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest

from bingo777.server import Aplicacion, crear_servidor

ADMIN = ("admin@bingo.local", "clave-admin-123")


class Cliente:
    def __init__(self, base: str) -> None:
        self.base = base
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def pedir(self, metodo: str, ruta: str, datos: dict | None = None):
        cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
        peticion = Request(
            self.base + ruta,
            data=cuerpo,
            method=metodo,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(peticion, timeout=5) as respuesta:
                return respuesta.status, json.loads(respuesta.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))


@pytest.fixture()
def app(tmp_path):
    aplicacion = Aplicacion.crear(
        ruta_db=str(tmp_path / "bingo.db"),
        api_key="",
        contrato="",
        admin_email=ADMIN[0],
        admin_clave=ADMIN[1],
    )
    servidor = crear_servidor(aplicacion, "127.0.0.1", 0)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}", aplicacion
    servidor.shutdown()
    servidor.server_close()


def registrar(cliente, email="ana@bingo.local", nombre="Ana", clave="clave-segura-1"):
    return cliente.pedir(
        "POST", "/api/registro", {"email": email, "nombre": nombre, "clave": clave}
    )


def entrar_admin(cliente):
    return cliente.pedir(
        "POST", "/api/entrar", {"email": ADMIN[0], "clave": ADMIN[1]}
    )


def ingresar(cliente, monto="10,00"):
    return cliente.pedir(
        "POST",
        "/api/monedero/ingreso",
        {"monto": monto, "metodo": "pago_movil", "referencia": "REF-1"},
    )


def aprobar_ingreso(cliente_admin, app, solicitud_id):
    return cliente_admin.pedir(
        "POST", f"/api/admin/ingresos/{solicitud_id}", {"accion": "aprobar"}
    )


def test_health(app):
    base, _ = app
    estado, datos = Cliente(base).pedir("GET", "/api/health")
    assert estado == 200
    assert datos["estado"] == "ok"


def test_pagina_principal(app):
    base, _ = app
    estado, _ = Cliente(base).pedir("GET", "/api/health")
    assert estado == 200
    with build_opener().open(base + "/", timeout=5) as respuesta:
        html = respuesta.read().decode("utf-8")
    assert "Bingo Pirámide 777" in html


def test_registro_y_sesion(app):
    base, _ = app
    cliente = Cliente(base)
    estado, datos = registrar(cliente)
    assert estado == 201
    assert datos["usuario"]["nombre"] == "Ana"
    assert datos["saldo"] == 0

    estado, datos = cliente.pedir("GET", "/api/yo")
    assert estado == 200
    assert datos["usuario"]["email"] == "ana@bingo.local"


def test_registro_duplicado_y_clave_corta(app):
    base, _ = app
    cliente = Cliente(base)
    assert registrar(cliente)[0] == 201
    estado, datos = registrar(cliente)
    assert estado == 400
    assert "ya tiene una cuenta" in datos["error"]

    estado, datos = registrar(Cliente(base), email="otro@bingo.local", clave="corta")
    assert estado == 400
    assert "al menos 8" in datos["error"]


def test_entrar_con_clave_incorrecta(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir(
        "POST", "/api/entrar", {"email": "ana@bingo.local", "clave": "incorrecta"}
    )
    assert estado == 401
    assert "incorrectos" in datos["error"]


def test_ingreso_aprobado_por_admin(app):
    base, aplicacion = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = ingresar(cliente)
    assert estado == 201

    estado, datos = cliente.pedir("GET", "/api/monedero")
    assert datos["saldo"] == 0
    assert datos["ingresos"][0]["estado"] == "pendiente"

    admin = Cliente(base)
    assert entrar_admin(admin)[0] == 200
    estado, datos = admin.pedir("GET", "/api/admin/solicitudes")
    assert len(datos["ingresos"]) == 1
    solicitud_id = datos["ingresos"][0]["id"]

    estado, _ = aprobar_ingreso(admin, aplicacion, solicitud_id)
    assert estado == 200

    estado, datos = cliente.pedir("GET", "/api/monedero")
    assert datos["saldo"] == 1000
    assert datos["saldo_texto"] == "Bs 10,00"


def test_jugador_no_puede_entrar_al_panel_admin(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir("GET", "/api/admin/resumen")
    assert estado == 403
    assert "administración" in datos["error"]


def test_comprar_cartones_y_estado(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    _, datos = ingresar(cliente, "20,00")
    admin = Cliente(base)
    entrar_admin(admin)
    _, solicitudes = admin.pedir("GET", "/api/admin/solicitudes")
    aprobar_ingreso(admin, None, solicitudes["ingresos"][0]["id"])

    estado, datos = cliente.pedir("POST", "/api/salas/dubai/comprar", {"cantidad": 2})
    assert estado == 200
    assert len(datos["tickets"]) == 2
    assert datos["saldo"] == 1000

    estado, datos = cliente.pedir("GET", "/api/salas/dubai/estado")
    assert estado == 200
    assert datos["fase"] == "esperando"
    assert datos["bote_cents"] == 1000
    assert len(datos["mis_cartones"]) == 2
    assert datos["reparto"]["premio"] == 800


def test_no_se_compra_sin_saldo(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir("POST", "/api/salas/dubai/comprar", {"cantidad": 1})
    assert estado == 400
    assert "Saldo insuficiente" in datos["error"]


def test_bingo_antes_de_empezar_es_rechazado(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir("POST", "/api/salas/dubai/bingo")
    assert estado == 400
    assert "No hay una partida" in datos["error"]


def test_retiro_solicitado_y_aprobado(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    ingresar(cliente, "10,00")
    admin = Cliente(base)
    entrar_admin(admin)
    _, solicitudes = admin.pedir("GET", "/api/admin/solicitudes")
    aprobar_ingreso(admin, None, solicitudes["ingresos"][0]["id"])

    estado, datos = cliente.pedir(
        "POST",
        "/api/monedero/retiro",
        {"monto": "5,00", "metodo": "transferencia", "destino": "0123-4567"},
    )
    assert estado == 201

    estado, datos = cliente.pedir("GET", "/api/monedero")
    assert datos["saldo"] == 1000
    assert datos["retiros"][0]["estado"] == "pendiente"

    estado, _ = admin.pedir("POST", f"/api/admin/retiros/{datos['retiros'][0]['id']}", {"accion": "aprobar"})
    assert estado == 200

    estado, datos = cliente.pedir("GET", "/api/monedero")
    assert datos["saldo"] == 500


def test_retiro_sin_saldo(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir(
        "POST",
        "/api/monedero/retiro",
        {"monto": "5,00", "metodo": "transferencia", "destino": "0123"},
    )
    assert estado == 400
    assert "Saldo insuficiente" in datos["error"]


def test_crear_sala_de_anfitrion(app):
    base, _ = app
    cliente = Cliente(base)
    registrar(cliente)
    estado, datos = cliente.pedir(
        "POST", "/api/salas", {"nombre": "Sala de Ana", "modo": "linea", "precio": "2,00"}
    )
    assert estado == 201
    assert datos["sala"]["precio_cents"] == 200
    assert datos["sala"]["anfitrion"] == "Ana"

    estado, datos = cliente.pedir("GET", "/api/salas")
    assert any(sala["anfitrion"] == "Ana" for sala in datos["salas"])


def test_salas_sembradas(app):
    base, _ = app
    estado, datos = Cliente(base).pedir("GET", "/api/salas")
    assert estado == 200
    nombres = [sala["nombre"] for sala in datos["salas"]]
    assert nombres == ["Dubai", "Roma", "Estelar"]
    assert [sala["precio_cents"] for sala in datos["salas"]] == [500, 1000, 2000]


def test_token_sin_configurar(app):
    base, _ = app
    estado, datos = Cliente(base).pedir("GET", "/api/token")
    assert estado == 200
    assert datos["token"]["configurado"] is False


def test_ruta_desconocida(app):
    base, _ = app
    estado, datos = Cliente(base).pedir("GET", "/api/no-existe")
    assert estado == 404


def test_sesion_no_se_cachea_entre_peticiones_de_la_misma_conexion(app):
    base, _ = app
    host, puerto = base.replace("http://", "").split(":")
    conexion = http.client.HTTPConnection(host, int(puerto), timeout=5)

    conexion.request("GET", "/api/yo")
    respuesta = conexion.getresponse()
    assert json.loads(respuesta.read())["usuario"] is None

    conexion.request(
        "POST",
        "/api/registro",
        json.dumps({"email": "keep@bingo.local", "nombre": "Keep", "clave": "clave-segura-1"}),
        {"Content-Type": "application/json"},
    )
    respuesta = conexion.getresponse()
    assert respuesta.status == 201
    respuesta.read()
    cookie = respuesta.getheader("Set-Cookie").split(";")[0]

    conexion.request("GET", "/api/yo", headers={"Cookie": cookie})
    respuesta = conexion.getresponse()
    datos = json.loads(respuesta.read())
    conexion.close()

    assert datos["usuario"]["email"] == "keep@bingo.local"
