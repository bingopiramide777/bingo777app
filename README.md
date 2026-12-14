# Bingo Pirámide 777

[![CI](https://github.com/bingopiramide777/bingo777app/actions/workflows/ci.yml/badge.svg)](https://github.com/bingopiramide777/bingo777app/actions/workflows/ci.yml)

Sala de bingo de 75 bolas con cartones de 5×5, bombo sin repetición, cantadas verificadas
contra las bolas sorteadas, cuentas de jugador, monedero en bolívares y salas propias.

El motor del juego, la base de datos y el servidor usan **solo la biblioteca estándar de
Python 3.11+**. No hay dependencias de terceros en producción: el frontend es HTML, CSS y
JavaScript sin frameworks, y la persistencia es SQLite.

## Cómo funciona una partida

1. Un jugador compra cartones en una sala. El importe pasa al bote de la partida.
2. La partida arranca cuando pasa la ventana de espera (20 s por defecto) y hay al menos un
   cartón vendido.
3. El bombo sortea una bola cada 3 s sin repetir ningún número del 1 al 75.
4. Cada jugador pulsa **¡BINGO!** cuando cree que su cartón cumple el patrón de la sala.
   El servidor recalcula el cartón contra las bolas cantadas: si no cumple, la cantada se
   rechaza y el jugador puede seguir; si cumple, la partida termina y se paga el premio.
5. Si se agotan las 75 bolas sin cantada válida, se busca el primer cartón que cumpla el
   patrón y se paga automáticamente. Si nadie cumple, el bote queda para la aplicación.

Reparto del bote: **80 % al ganador**, 15 % al anfitrión de la sala (si la sala es de un
jugador) y el resto para la plataforma. El centro del cartón (N, fila 3) es libre.

| Modo de sala | Patrón que paga |
| --- | --- |
| Línea | Cualquier fila, columna, diagonal o las cuatro esquinas |
| Esquinas | Solo las cuatro esquinas del cartón |
| Cartón lleno | Las 24 casillas con número |

## Arranque rápido

```bash
git clone https://github.com/bingopiramide777/bingo777app.git
cd bingo777app

# sin dependencias: solo Python 3.11+
BINGO_ADMIN_CLAVE="clave-admin-123" python3 run.py
```

Abre <http://localhost:8000>. En el primer arranque se crea la cuenta de administración
`bingopiramide777@gmail.com` (o la que indiques en `BINGO_ADMIN_EMAIL`).

Flujo de prueba completo:

1. **Crear cuenta** desde el botón *Entrar*.
2. **Monedero → Declarar un ingreso** con el monto y la referencia del pago.
3. Entrar como administración y aprobar la solicitud, o aprobarla por API:

```bash
curl -c admin.txt -X POST localhost:8000/api/entrar \
  -H 'Content-Type: application/json' \
  -d '{"email":"bingopiramide777@gmail.com","clave":"clave-admin-123"}'

curl -b admin.txt localhost:8000/api/admin/solicitudes
curl -b admin.txt -X POST localhost:8000/api/admin/ingresos/1 \
  -H 'Content-Type: application/json' -d '{"accion":"aprobar"}'
```

4. Comprar cartones en una sala y esperar el sorteo.

## Variables de entorno

Todas son opcionales. Las claves de API se leen **solo en el servidor**: nunca se envían al
navegador ni se guardan en la base de datos.

| Variable | Por defecto | Para qué sirve |
| --- | --- | --- |
| `PORT` | `8000` | Puerto HTTP |
| `BINGO_DB` | `bingo777.db` | Ruta del archivo SQLite |
| `BINGO_ADMIN_EMAIL` | `bingopiramide777@gmail.com` | Correo de la cuenta administradora |
| `BINGO_ADMIN_CLAVE` | *(vacío)* | Clave inicial de administración; si falta, no se crea la cuenta |
| `POLYGONSCAN_API_KEY` | *(vacío)* | Clave de PolygonScan para leer el token WTK |
| `POLYGON_CONTRATO` | *(vacío)* | Contrato ERC-20 a consultar (por defecto, WTK) |
| `BINGO_ESPERA` | `20` | Segundos de venta antes de cada partida |
| `BINGO_SORTEO` | `3` | Segundos entre bolas |
| `BINGO_CIERRE` | `8` | Segundos que se muestra el resultado antes de limpiar la mesa |
| `BINGO_LOG` | *(vacío)* | `1` para registrar cada petición HTTP en consola |

Copia `.env.example` a `.env` y ajusta lo que necesites. El archivo `.env` está ignorado
por git.

## Modo demo sin claves

Sin `POLYGONSCAN_API_KEY` la aplicación funciona igual. La vista *Token* muestra el estado
del contrato configurado y el endpoint responde con `"configurado": false`, sin llamar a
ningún servicio externo. El juego, las cuentas y el monedero no dependen de Polygon.

Con clave configurada, el servidor consulta el nombre, símbolo, decimales y suministro del
token WTK (`0x09b839f03d6266a18A898bF0be37a4e2fB94b4c8` en Polygon) y cachea la respuesta
para no agotar el límite de peticiones de PolygonScan.

## API

Todas las rutas devuelven JSON. La sesión viaja en la cookie `bingo_sid` (HttpOnly).

| Método y ruta | Descripción |
| --- | --- |
| `GET /api/health` | Estado del servicio y versión |
| `GET /api/salas` | Salas abiertas con precio, modo y bote actual |
| `POST /api/salas` | Crear una sala propia (jugador autenticado) |
| `GET /api/salas/{slug}` | Estado de la mesa: fase, bolas cantadas, jugadores, bote |
| `POST /api/salas/{slug}/comprar` | Comprar cartones (`{"cantidad": 1-5}`) |
| `POST /api/salas/{slug}/bingo` | Cantar bingo y verificar los cartones del jugador |
| `POST /api/registro` | Crear cuenta |
| `POST /api/entrar` | Iniciar sesión |
| `POST /api/salir` | Cerrar sesión |
| `GET /api/yo` | Usuario y saldo de la sesión actual |
| `GET /api/monedero` | Saldo, movimientos y solicitudes |
| `POST /api/monedero/ingreso` | Declarar un ingreso |
| `POST /api/monedero/retiro` | Solicitar un retiro |
| `GET /api/token` | Datos del token WTK (o estado no configurado) |
| `GET /api/admin/resumen` | Métricas globales (solo administración) |
| `GET /api/admin/solicitudes` | Ingresos y retiros pendientes |
| `POST /api/admin/ingresos/{id}` | Aprobar o rechazar un ingreso |
| `POST /api/admin/retiros/{id}` | Aprobar o rechazar un retiro |

## Estructura del proyecto

```
run.py                    Punto de entrada
bingo777/
  dinero.py               Importes en céntimos y formato Bs 0,00
  db.py                   Esquema SQLite y consultas
  cuentas.py              Registro, sesiones y contraseñas (PBKDF2-SHA256)
  monedero.py             Saldo, ingresos, retiros y movimientos
  salas.py                Salas, compra de cartones y verificación de cantadas
  polygon.py              Cliente de PolygonScan con caché y reintentos
  server.py               Servidor HTTP, rutas y archivos estáticos
  juego/
    cartones.py           Cartones de 5×5 con centro libre
    bombo.py              Bombo de 75 bolas sin repetición
    patrones.py           Línea, esquinas y cartón lleno
    partida.py            Fases, sorteo, cantadas y reparto del bote
  static/                 Frontend (index.html, css/app.css, js/app.js)
tests/                    Pruebas con pytest
```

## Pruebas

```bash
pip install -r requirements-dev.txt
python3 -m pytest -q
```

Las pruebas cubren el dinero, los cartones, los patrones, las fases de la partida y la API
completa (registro, sesión, monedero, compra, cantada y administración) sobre un servidor
real en un puerto libre.

## Docker

```bash
docker build -t bingo777 .
docker run --rm -p 8000:8000 -v bingo-datos:/data \
  -e BINGO_ADMIN_CLAVE=clave-admin-123 bingo777
```

O con Compose, tomando las variables de `.env`:

```bash
docker compose up --build
```

## Seguridad

- Las claves de API y la clave de administración se leen de variables de entorno y no se
  registran ni se devuelven al cliente.
- Las contraseñas se guardan con PBKDF2-SHA256 (120 000 iteraciones, sal aleatoria) y se
  comparan en tiempo constante.
- Las sesiones son tokens aleatorios de 32 bytes con caducidad de 7 días en cookie HttpOnly
  y SameSite=Lax.
- Las cantadas se validan en el servidor contra las bolas realmente sorteadas: el navegador
  solo dibuja el cartón, no decide premios.
- Los importes se manejan en céntimos enteros para evitar errores de coma flotante.
- El servidor limita el tamaño del cuerpo de las peticiones a 64 KB.

## Hoja de ruta

- Salas privadas con código de invitación y chat.
- Pago automático de retiros en WTK desde el monedero.
- Historial de partidas por jugador y ranking semanal.
- Notificaciones en tiempo real con Server-Sent Events.
