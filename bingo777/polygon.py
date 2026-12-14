"""Consulta on-chain del token en Polygon usando la API de Etherscan v2."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class ErrorPolygon(Exception):
    """La API on-chain no respondió o rechazó la consulta."""


def _decodificar_texto(datos_hex: str) -> str:
    if not datos_hex or not datos_hex.startswith("0x"):
        return ""
    crudo = bytes.fromhex(datos_hex[2:])
    if len(crudo) < 64:
        return ""
    desplazamiento = int.from_bytes(crudo[:32], "big")
    if desplazamiento + 32 > len(crudo):
        return ""
    longitud = int.from_bytes(crudo[desplazamiento : desplazamiento + 32], "big")
    texto = crudo[desplazamiento + 32 : desplazamiento + 32 + longitud]
    return texto.decode("utf-8", "replace").strip("\x00").strip()


class Polygon:
    def __init__(
        self,
        api_key: str,
        contrato: str,
        base_url: str = "https://api.etherscan.io/v2/api",
        chainid: int = 137,
        timeout: float = 8.0,
        ttl: float = 60.0,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.contrato = (contrato or "").strip()
        self.base_url = base_url.rstrip("/")
        self.chainid = chainid
        self.timeout = timeout
        self.ttl = ttl
        self._cache: tuple[float, dict] | None = None
        self._ultima_llamada = 0.0

    def info(self) -> dict:
        if not self.api_key:
            return {"configurado": False, "motivo": "Falta la variable POLYGONSCAN_API_KEY."}
        if not self.contrato:
            return {"configurado": False, "motivo": "Falta la variable POLYGON_CONTRATO."}
        if self._cache and self._cache[0] > time.monotonic():
            return self._cache[1]

        try:
            bruto = self._llamar(
                {"module": "stats", "action": "tokensupply", "contractaddress": self.contrato}
            )
            decimales = self._entero("0x313ce567")
            simbolo = _decodificar_texto(self._llamar_proxy("0x95d89b41"))
            nombre = _decodificar_texto(self._llamar_proxy("0x06fdde03"))
            bloque = self._llamar({"module": "proxy", "action": "eth_blockNumber"})
        except (ErrorPolygon, ValueError) as exc:
            return {"configurado": True, "contrato": self.contrato, "error": str(exc)}

        try:
            suministro_bruto = int(bruto)
        except (TypeError, ValueError) as exc:
            raise ErrorPolygon("La API devolvió un suministro ilegible.") from exc

        resultado = {
            "configurado": True,
            "contrato": self.contrato,
            "cadena": f"Polygon ({self.chainid})",
            "simbolo": simbolo or "—",
            "nombre": nombre or "—",
            "decimales": decimales,
            "suministro_bruto": suministro_bruto,
            "suministro": suministro_bruto / (10**decimales) if decimales <= 36 else suministro_bruto,
            "bloque": int(bloque, 16) if isinstance(bloque, str) and bloque.startswith("0x") else bloque,
            "consultado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self._cache = (time.monotonic() + self.ttl, resultado)
        return resultado

    def _llamar_proxy(self, datos: str) -> str:
        return self._llamar(
            {
                "module": "proxy",
                "action": "eth_call",
                "to": self.contrato,
                "data": datos,
                "tag": "latest",
            }
        )

    def _entero(self, datos: str) -> int:
        respuesta = self._llamar_proxy(datos)
        if not isinstance(respuesta, str) or not respuesta.startswith("0x"):
            raise ErrorPolygon("La API devolvió un valor ilegible.")
        return int(respuesta, 16)

    def _llamar(self, parametros: dict) -> str:
        ultimo_error: ErrorPolygon | None = None
        for intento in range(3):
            try:
                return self._llamar_una_vez(parametros)
            except ErrorPolygon as exc:
                ultimo_error = exc
                if "rate limit" in str(exc).lower() and intento < 2:
                    time.sleep(0.5)
                    continue
                raise
        raise ultimo_error or ErrorPolygon("No se pudo consultar Polygon.")

    def _llamar_una_vez(self, parametros: dict) -> str:
        espera = 0.35 - (time.monotonic() - self._ultima_llamada)
        if espera > 0:
            time.sleep(espera)
        self._ultima_llamada = time.monotonic()

        consulta = {**parametros, "chainid": self.chainid, "apikey": self.api_key}
        url = f"{self.base_url}?{urlencode(consulta)}"
        peticion = Request(url, headers={"User-Agent": "BingoPiramide777/1.0", "Accept": "application/json"})
        try:
            with urlopen(peticion, timeout=self.timeout) as respuesta:
                cuerpo = json.loads(respuesta.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ErrorPolygon(f"No se pudo consultar Polygon: {exc.__class__.__name__}.") from exc

        if "result" not in cuerpo:
            raise ErrorPolygon("La API de Polygon devolvió una respuesta inesperada.")
        if cuerpo.get("status") == "0":
            mensaje = str(cuerpo.get("result") or cuerpo.get("message") or "Error desconocido.")
            if "invalid api key" in mensaje.lower():
                raise ErrorPolygon("La API rechazó la clave POLYGONSCAN_API_KEY.")
            raise ErrorPolygon(mensaje)
        return cuerpo["result"]
