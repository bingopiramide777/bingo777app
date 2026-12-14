# Notas para agentes

## Comandos

- Arrancar en local: `BINGO_ADMIN_CLAVE=clave-admin-123 python3 run.py` (puerto 8000).
- Pruebas: `python3 -m pytest -q` (necesita `pip install -r requirements-dev.txt`).
- Ritmo rápido para demos: `BINGO_ESPERA=4 BINGO_SORTEO=0.25 python3 run.py`.

## Convenciones

- Código y textos de interfaz en español; identificadores sin acentos.
- Sin dependencias de ejecución: solo biblioteca estándar (http.server, sqlite3, hashlib).
- Importes siempre en céntimos enteros; formato de salida con `bingo777.dinero`.
- Las claves de API se leen de variables de entorno en el servidor y nunca llegan al cliente.
- Las reglas del juego se validan en el servidor; el frontend solo dibuja el estado.
- El servidor usa HTTP/1.1 con keep-alive: el mismo objeto `Manejador` atiende varias
  peticiones seguidas, así que todo estado por petición (sesión, cookie pendiente) se
  reinicia al inicio de `_despachar`.

## Estructura

- `bingo777/juego/` motor puro (cartones, bombo, patrones, partida) sin HTTP ni SQLite.
- `bingo777/salas.py` une salas, compra de cartones y verificación de cantadas.
- `bingo777/server.py` expone la API y sirve `static/`.
- Las pruebas de API arrancan un servidor real en un puerto libre, sin mocks.
