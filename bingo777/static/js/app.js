const $ = (selector, root = document) => root.querySelector(selector);
const vista = $("#vista");
const avisoEl = $("#aviso");

const MODOS = { linea: "Línea", esquinas: "Esquinas", carton_lleno: "Cartón lleno" };
const FASES = {
  esperando: "Esperando jugadores",
  jugando: "Sorteando",
  terminada: "Partida terminada",
  cerrada: "Cerrada",
  sin_partida: "Sin partida",
};
const LETRAS = ["B", "I", "N", "G", "O"];
const METODOS = { pago_movil: "Pago Móvil", transferencia: "Transferencia", usdt: "USDT" };

const estado = {
  usuario: null,
  saldo: 0,
  salaSlug: null,
  temporizador: null,
};

// --- utilidades ------------------------------------------------------------

function formatear(centimos) {
  const valor = Number(centimos) || 0;
  const negativo = valor < 0;
  const absoluto = Math.abs(valor);
  const enteros = Math.floor(absoluto / 100).toLocaleString("es-VE");
  const resto = String(absoluto % 100).padStart(2, "0");
  return `${negativo ? "-" : ""}Bs ${enteros},${resto}`;
}

function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (caracter) => {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[caracter];
  });
}

function letraDe(numero) {
  if (numero <= 15) return "B";
  if (numero <= 30) return "I";
  if (numero <= 45) return "N";
  if (numero <= 60) return "G";
  return "O";
}

async function pedir(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: { Accept: "application/json" } };
  if (cuerpo !== undefined) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo);
  }
  const respuesta = await fetch(ruta, opciones);
  let datos = {};
  try {
    datos = await respuesta.json();
  } catch {
    datos = {};
  }
  if (!respuesta.ok) {
    throw new Error(datos.error || datos.mensaje || `Error ${respuesta.status}`);
  }
  return datos;
}

let avisoTemporizador = null;
function avisar(mensaje, tipo = "") {
  avisoEl.hidden = false;
  avisoEl.className = `aviso ${tipo}`;
  avisoEl.textContent = mensaje;
  clearTimeout(avisoTemporizador);
  avisoTemporizador = setTimeout(() => {
    avisoEl.hidden = true;
  }, 4500);
}

// --- sesión ----------------------------------------------------------------

function pintarSesion() {
  $("#saldo").textContent = formatear(estado.saldo);
  const dentro = Boolean(estado.usuario);
  $("#btn-entrar").hidden = dentro;
  $("#bloque-usuario").hidden = !dentro;
  if (dentro) $("#nombre-usuario").textContent = estado.usuario.nombre;
  const admin = dentro && estado.usuario.rol === "admin";
  document.querySelector('[data-nav="admin"]').hidden = !admin;
}

async function cargarSesion() {
  try {
    const datos = await pedir("GET", "/api/yo");
    estado.usuario = datos.usuario;
    estado.saldo = datos.saldo;
  } catch {
    estado.usuario = null;
    estado.saldo = 0;
  }
  pintarSesion();
}

// --- navegación ------------------------------------------------------------

function pararTemporizador() {
  if (estado.temporizador) {
    clearInterval(estado.temporizador);
    estado.temporizador = null;
  }
}

function marcarMenu(seccion) {
  document.querySelectorAll(".menu a").forEach((enlace) => {
    enlace.classList.toggle("activo", enlace.dataset.nav === seccion);
  });
}

async function navegar() {
  pararTemporizador();
  const ruta = location.hash.replace(/^#\/?/, "");
  const [seccion, parametro] = ruta.split("/");
  marcarMenu(seccion || "lobby");
  vista.innerHTML = '<div class="vacio">Cargando…</div>';
  if (estado.usuario) await cargarSesion();
  try {
    if (!seccion) return await pintarLobby();
    if (seccion === "monedero") return await pintarMonedero();
    if (seccion === "token") return await pintarToken();
    if (seccion === "admin") return await pintarAdmin();
    if (seccion === "sala") return await pintarSala(parametro);
    vista.innerHTML = '<div class="vacio">Esa página no existe.</div>';
  } catch (error) {
    vista.innerHTML = `<div class="vacio">${escapar(error.message)}</div>`;
  }
}

// --- lobby -----------------------------------------------------------------

function tarjetaSala(sala) {
  const casa = !sala.anfitrion;
  const fase = sala.fase || "sin_partida";
  const insignia = fase === "jugando" ? "viva" : fase === "esperando" ? "espera" : "";
  return `
    <article class="sala-tarjeta ${casa ? "casa" : "anfitrion"}">
      <div class="sala-cabeza">
        <div>
          <h3 class="sala-nombre">${escapar(sala.nombre)}</h3>
          <span class="sala-modo">${MODOS[sala.modo] || escapar(sala.modo)}</span>
        </div>
        <span class="sala-precio">${formatear(sala.precio_cents)}</span>
      </div>
      <div class="sala-datos">
        <span>Jugadores <strong>${sala.jugadores}</strong></span>
        <span>Bote <strong>${formatear(sala.bote_cents)}</strong></span>
      </div>
      <div class="sala-datos">
        <span class="insignia ${insignia}">${FASES[fase] || escapar(fase)}</span>
        <span>${casa ? "Sala de la casa" : `Anfitrión: ${escapar(sala.anfitrion)}`}</span>
      </div>
      <a class="boton" href="#/sala/${sala.slug}">Entrar a jugar</a>
    </article>`;
}

async function pintarLobby() {
  const { salas } = await pedir("GET", "/api/salas");
  const bote = salas.reduce((suma, sala) => suma + (sala.bote_cents || 0), 0);
  vista.innerHTML = `
    <section class="heroe">
      <div class="heroe-texto">
        <p class="etiqueta">Bingo de 75 bolas</p>
        <h1>Tu suerte, en pirámide</h1>
        <p>Compra tu cartón, sigue las bolas y canta bingo. El ganador se lleva el 80 % del bote
        y cada cantada se comprueba contra las bolas cantadas: las trampas no pagan.</p>
        <div class="acciones">
          <a class="boton" href="#/monedero">Recargar monedero</a>
          <button class="boton boton-fantasma" type="button" id="btn-nueva-sala">Crear mi sala</button>
        </div>
      </div>
      <aside class="bote-tarjeta">
        <h2>Bote en juego</h2>
        <div class="bote-cifra">${formatear(bote)}</div>
        <div class="bote-detalle">${salas.length} salas abiertas · 80 % para el ganador<br />
        Pagos en bolívares · cartones desde ${formatear(100)}</div>
      </aside>
    </section>
    <section>
      <div class="titulo-seccion">
        <h2>Salas</h2>
        <span class="insignia">${salas.length} disponibles</span>
      </div>
      <div class="salas">${salas.map(tarjetaSala).join("")}</div>
    </section>
    <section id="panel-nueva-sala" class="tarjeta" hidden style="margin-top:22px">
      <h2>Crear mi sala</h2>
      <p class="nota">Tú pones el nombre y el precio. El ganador cobra el 80 %, tú el 10 % y la app el 10 %.</p>
      <form class="formulario" id="form-sala">
        <label>Nombre de la sala
          <input name="nombre" maxlength="30" minlength="3" required placeholder="Sala de Ana" />
        </label>
        <label>Modo
          <select name="modo">
            <option value="linea">Línea</option>
            <option value="esquinas">Esquinas</option>
            <option value="carton_lleno">Cartón lleno</option>
          </select>
        </label>
        <label>Precio del cartón (Bs)
          <input name="precio" inputmode="decimal" required placeholder="2,00" />
        </label>
        <div class="acciones">
          <button class="boton" type="submit">Crear sala</button>
        </div>
      </form>
    </section>`;

  $("#btn-nueva-sala").addEventListener("click", () => {
    if (!estado.usuario) return abrirAcceso("registro");
    const panel = $("#panel-nueva-sala");
    panel.hidden = !panel.hidden;
  });

  $("#form-sala").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datos = new FormData(evento.target);
    try {
      const respuesta = await pedir("POST", "/api/salas", {
        nombre: datos.get("nombre"),
        modo: datos.get("modo"),
        precio: datos.get("precio"),
      });
      avisar("Sala creada. ¡A llenarla!", "bueno");
      location.hash = `#/sala/${respuesta.sala.slug}`;
    } catch (error) {
      avisar(error.message, "malo");
    }
  });
}

// --- sala ------------------------------------------------------------------

async function pintarSala(slug) {
  if (!slug) throw new Error("Falta la sala.");
  estado.salaSlug = slug;
  const datos = await pedir("GET", `/api/salas/${slug}`);
  const sala = datos.sala;

  vista.innerHTML = `
    <section class="mesa">
      <div class="mesa-cabeza">
        <div>
          <p class="etiqueta" style="color:#04301f">Sala</p>
          <h1>${escapar(sala.nombre)}</h1>
          <span class="sala-modo">${MODOS[sala.modo] || escapar(sala.modo)}</span>
        </div>
        <div class="mesa-cifras">
          <div class="cifra"><small>Cartón</small><strong>${formatear(sala.precio_cents)}</strong></div>
          <div class="cifra"><small>Bote</small><strong id="mesa-bote">—</strong></div>
          <div class="cifra"><small>Premio 80 %</small><strong id="mesa-premio">—</strong></div>
        </div>
      </div>
      <div class="mesa-cuerpo">
        <div class="panel panel-oscuro">
          <div class="bombo">
            <span class="bola-letra" id="bola-letra">Bola</span>
            <div class="bola vacia" id="bola-actual">—</div>
            <span class="estado-fase" id="mesa-fase">—</span>
            <span class="contador" id="mesa-contador">—</span>
          </div>
          <button class="boton boton-bingo" id="btn-bingo" type="button">¡BINGO!</button>
          <p class="subtitulo" style="margin-top:18px">Jugadores</p>
          <ul class="jugadores" id="mesa-jugadores"></ul>
        </div>
        <div class="panel">
          <p class="subtitulo" style="color:#4a5568">Mis cartones</p>
          <div class="cartones" id="mesa-cartones"></div>
          <div class="compra" id="mesa-compra">
            <select id="cantidad" aria-label="Cantidad de cartones">
              ${[1, 2, 3, 4, 5].map((n) => `<option value="${n}">${n} cartón${n > 1 ? "es" : ""}</option>`).join("")}
            </select>
            <button class="boton boton-verde" id="btn-comprar" type="button">Comprar cartones</button>
            <span class="nota" id="compra-nota"></span>
          </div>
          <div id="mesa-resultado"></div>
        </div>
      </div>
      <div class="numeros">
        <p class="subtitulo" style="color:#04301f">Bolas cantadas</p>
        <div class="columnas-numeros" id="mesa-numeros"></div>
      </div>
    </section>`;

  pintarTableroNumeros();
  $("#btn-comprar").addEventListener("click", comprarCartones);
  $("#btn-bingo").addEventListener("click", cantarBingo);
  pintarEstado(datos.estado);
  estado.temporizador = setInterval(() => actualizarSala(slug), 1500);
}

function pintarTableroNumeros() {
  const contenedor = $("#mesa-numeros");
  contenedor.innerHTML = LETRAS.map((letra, indice) => {
    const desde = indice * 15 + 1;
    const celdas = Array.from({ length: 15 }, (_, i) => {
      const numero = desde + i;
      return `<span class="celda-numero" id="num-${numero}">${numero}</span>`;
    }).join("");
    return `<div class="columna-numeros"><h3>${letra}</h3><div class="celdas">${celdas}</div></div>`;
  }).join("");
}

function tarjetaCarton(carton) {
  const filas = [];
  for (let fila = 0; fila < 5; fila += 1) {
    const celdas = LETRAS.map((letra) => {
      const numero = carton.carton[letra][fila];
      if (numero === null) return '<td class="libre">★</td>';
      const marcado = carton.marcados.includes(numero) ? "marcado" : "";
      return `<td class="${marcado}">${numero}</td>`;
    }).join("");
    filas.push(`<tr>${celdas}</tr>`);
  }
  return `
    <article class="carton">
      <table>
        <thead><tr>${LETRAS.map((letra) => `<th>${letra}</th>`).join("")}</tr></thead>
        <tbody>${filas.join("")}</tbody>
      </table>
      <div class="carton-pie">
        <span>Cartón #${carton.ticket_id}</span>
        <span>${carton.bingo ? "¡Bingo!" : ""}</span>
      </div>
    </article>`;
}

function pintarEstado(datos) {
  const bote = $("#mesa-bote");
  if (!bote) return;

  bote.textContent = formatear(datos.bote_cents);
  $("#mesa-premio").textContent = formatear(datos.reparto.premio);
  $("#mesa-fase").textContent = FASES[datos.fase] || datos.fase;

  const bola = $("#bola-actual");
  const letra = $("#bola-letra");
  if (datos.ultima_bola) {
    const letraBola = letraDe(datos.ultima_bola);
    bola.className = `bola ${letraBola}`;
    bola.textContent = datos.ultima_bola;
    letra.textContent = `Bola ${letraBola}`;
  } else {
    bola.className = "bola vacia";
    bola.textContent = "—";
    letra.textContent = "Bola";
  }

  let contador = "—";
  if (datos.fase === "esperando") contador = `Empieza en ${datos.segundos}s`;
  else if (datos.fase === "jugando")
    contador = datos.segundos > 0 ? `Próxima bola en ${datos.segundos}s` : "Sorteando…";
  else if (datos.fase === "terminada") contador = "Resultado";
  else if (datos.fase === "sin_partida") contador = "Compra un cartón";
  $("#mesa-contador").textContent = contador;

  const jugadores = $("#mesa-jugadores");
  jugadores.innerHTML = datos.jugadores.length
    ? datos.jugadores
        .map(
          (jugador) =>
            `<li><span>${escapar(jugador.nombre)}</span><b>${jugador.cartones} cartón${jugador.cartones > 1 ? "es" : ""}</b></li>`
        )
        .join("")
    : "<li><span>Todavía nadie</span><b>0</b></li>";

  const cartones = $("#mesa-cartones");
  cartones.innerHTML = datos.mis_cartones.length
    ? datos.mis_cartones.map(tarjetaCarton).join("")
    : '<p class="vacio">Aún no tienes cartones en esta partida.</p>';

  const comprar = $("#btn-comprar");
  const puedeComprar = datos.fase === "esperando" || datos.fase === "sin_partida";
  comprar.disabled = !puedeComprar || !estado.usuario;
  $("#compra-nota").textContent = !estado.usuario
    ? "Inicia sesión para comprar."
    : puedeComprar
      ? `Saldo: ${formatear(estado.saldo)}`
      : "La partida ya empezó: espera a la siguiente.";

  const resultado = $("#mesa-resultado");
  if (datos.resultado && !datos.resultado.sin_ganador) {
    resultado.innerHTML = `
      <div class="resultado">
        <h3>¡Bingo de ${escapar(datos.resultado.ganador)}!</h3>
        <p>Premio ${formatear(datos.resultado.premio)} · bote ${formatear(datos.resultado.bote)} · patrones: ${escapar(
          (datos.resultado.patrones || []).join(", ")
        )}</p>
      </div>`;
  } else if (datos.resultado && datos.resultado.sin_ganador) {
    resultado.innerHTML = `
      <div class="resultado">
        <h3>Partida sin ganador</h3>
        <p>Se agotaron las 75 bolas y nadie cantó bingo.</p>
      </div>`;
  } else {
    resultado.innerHTML = "";
  }

  const llamadas = new Set(datos.bolas);
  for (let numero = 1; numero <= 75; numero += 1) {
    const celda = document.getElementById(`num-${numero}`);
    if (celda) celda.classList.toggle("llamado", llamadas.has(numero));
  }
}

async function actualizarSala(slug) {
  try {
    const datos = await pedir("GET", `/api/salas/${slug}/estado`);
    pintarEstado(datos);
  } catch {
    /* reintenta en el siguiente ciclo */
  }
}

async function comprarCartones() {
  const cantidad = Number($("#cantidad").value);
  try {
    const datos = await pedir("POST", `/api/salas/${estado.salaSlug}/comprar`, { cantidad });
    estado.saldo = datos.saldo;
    pintarSesion();
    avisar(`Compraste ${cantidad} cartón(es). ¡Suerte!`, "bueno");
    pintarEstado(datos.estado);
  } catch (error) {
    avisar(error.message, "malo");
  }
}

async function cantarBingo() {
  try {
    const datos = await pedir("POST", `/api/salas/${estado.salaSlug}/bingo`);
    estado.saldo = datos.saldo;
    pintarSesion();
    avisar(datos.mensaje, datos.ok ? "bueno" : "malo");
    await actualizarSala(estado.salaSlug);
  } catch (error) {
    avisar(error.message, "malo");
  }
}

// --- monedero --------------------------------------------------------------

function tablaMovimientos(movimientos) {
  if (!movimientos.length) return '<p class="vacio">Sin movimientos todavía.</p>';
  return `
    <table class="tabla">
      <thead><tr><th>Fecha</th><th>Concepto</th><th class="num">Importe</th></tr></thead>
      <tbody>
        ${movimientos
          .map(
            (mov) => `
          <tr>
            <td>${escapar(mov.creado_en.slice(0, 10))}</td>
            <td>${escapar(mov.nota || mov.tipo)}</td>
            <td class="num">${formatear(mov.centimos)}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

function tablaSolicitudes(solicitudes, tipo) {
  if (!solicitudes.length) return '<p class="vacio">Sin solicitudes.</p>';
  return `
    <table class="tabla">
      <thead><tr><th>#</th><th>Método</th><th class="num">Monto</th><th>Estado</th></tr></thead>
      <tbody>
        ${solicitudes
          .map(
            (solicitud) => `
          <tr>
            <td>${solicitud.id}</td>
            <td>${METODOS[solicitud.metodo] || escapar(solicitud.metodo)}</td>
            <td class="num">${formatear(solicitud.centimos)}</td>
            <td><span class="estado-pildora ${solicitud.estado}">${solicitud.estado}</span></td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

async function pintarMonedero() {
  if (!estado.usuario) {
    abrirAcceso("entrar");
    throw new Error("Inicia sesión para ver tu monedero.");
  }
  const datos = await pedir("GET", "/api/monedero");
  estado.saldo = datos.saldo;
  pintarSesion();

  vista.innerHTML = `
    <section class="titulo-seccion"><h2>Mi monedero</h2><span class="insignia">Bolívares</span></section>
    <div class="rejilla-dos" style="margin-bottom:20px">
      <div class="tarjeta">
        <p class="etiqueta">Saldo disponible</p>
        <p class="saldo-grande">${datos.saldo_texto}</p>
        <p class="nota">Los ingresos se acreditan cuando la administración confirma el pago.</p>
      </div>
      <div class="tarjeta">
        <h2>Declarar un ingreso</h2>
        <p class="nota">Pago Móvil, transferencia o USDT. Escribe la referencia exacta.</p>
        <form class="formulario" id="form-ingreso">
          <label>Monto (Bs) <input name="monto" inputmode="decimal" required placeholder="10,00" /></label>
          <label>Método
            <select name="metodo">
              <option value="pago_movil">Pago Móvil</option>
              <option value="transferencia">Transferencia</option>
              <option value="usdt">USDT</option>
            </select>
          </label>
          <label>Referencia <input name="referencia" required maxlength="40" placeholder="123456" /></label>
          <button class="boton" type="submit">Enviar solicitud</button>
        </form>
      </div>
      <div class="tarjeta">
        <h2>Pedir un retiro</h2>
        <p class="nota">El retiro se paga cuando la administración lo aprueba.</p>
        <form class="formulario" id="form-retiro">
          <label>Monto (Bs) <input name="monto" inputmode="decimal" required placeholder="5,00" /></label>
          <label>Método
            <select name="metodo">
              <option value="pago_movil">Pago Móvil</option>
              <option value="transferencia">Transferencia</option>
              <option value="usdt">USDT</option>
            </select>
          </label>
          <label>Destino <input name="destino" required maxlength="60" placeholder="0123-4567" /></label>
          <button class="boton boton-fantasma" type="submit">Solicitar retiro</button>
        </form>
      </div>
    </div>
    <div class="rejilla-dos">
      <div class="tarjeta">
        <h2>Movimientos</h2>
        ${tablaMovimientos(datos.movimientos)}
      </div>
      <div class="tarjeta">
        <h2>Mis solicitudes</h2>
        <h3>Ingresos</h3>
        ${tablaSolicitudes(datos.ingresos)}
        <h3>Retiros</h3>
        ${tablaSolicitudes(datos.retiros)}
      </div>
    </div>`;

  $("#form-ingreso").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datosForm = new FormData(evento.target);
    try {
      await pedir("POST", "/api/monedero/ingreso", {
        monto: datosForm.get("monto"),
        metodo: datosForm.get("metodo"),
        referencia: datosForm.get("referencia"),
      });
      avisar("Ingreso declarado. Espera la confirmación.", "bueno");
      pintarMonedero();
    } catch (error) {
      avisar(error.message, "malo");
    }
  });

  $("#form-retiro").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const datosForm = new FormData(evento.target);
    try {
      await pedir("POST", "/api/monedero/retiro", {
        monto: datosForm.get("monto"),
        metodo: datosForm.get("metodo"),
        destino: datosForm.get("destino"),
      });
      avisar("Retiro solicitado.", "bueno");
      pintarMonedero();
    } catch (error) {
      avisar(error.message, "malo");
    }
  });
}

// --- token -----------------------------------------------------------------

async function pintarToken() {
  const { token } = await pedir("GET", "/api/token");
  let cuerpo;
  if (!token.configurado) {
    cuerpo = `
      <div class="resultado">
        <h3>Panel on-chain sin configurar</h3>
        <p>${escapar(token.motivo || "")} Define <code>POLYGONSCAN_API_KEY</code> y
        <code>POLYGON_CONTRATO</code> en el servidor para leer el token BGP777 en Polygon.</p>
      </div>`;
  } else if (token.error) {
    cuerpo = `
      <div class="resultado">
        <h3>No se pudo leer el contrato</h3>
        <p>${escapar(token.error)}</p>
      </div>`;
  } else {
    cuerpo = `
      <div class="metricas">
        <div class="metrica"><small>Token</small><strong>${escapar(token.simbolo)}</strong></div>
        <div class="metrica"><small>Decimales</small><strong>${token.decimales}</strong></div>
        <div class="metrica"><small>Suministro</small><strong>${Number(token.suministro).toLocaleString("es-VE")}</strong></div>
        <div class="metrica"><small>Bloque</small><strong>${Number(token.bloque).toLocaleString("es-VE")}</strong></div>
      </div>
      <table class="tabla">
        <tbody>
          <tr><th>Red</th><td>${escapar(token.cadena)}</td></tr>
          <tr><th>Contrato</th><td><code>${escapar(token.contrato)}</code></td></tr>
          <tr><th>Nombre</th><td>${escapar(token.nombre)}</td></tr>
          <tr><th>Consultado</th><td>${escapar(token.consultado_en)}</td></tr>
        </tbody>
      </table>`;
  }

  vista.innerHTML = `
    <section class="titulo-seccion"><h2>Token en Polygon</h2><span class="insignia">Solo lectura</span></section>
    <div class="rejilla-dos">
      <div class="tarjeta">
        <h2>Datos on-chain</h2>
        <p class="nota">Consulta directa a la API de Etherscan v2 (cadena 137). La clave vive
        en el servidor y nunca se envía al navegador.</p>
        ${cuerpo}
      </div>
      <div class="tarjeta">
        <h2>Cómo se usa la clave</h2>
        <p class="nota">El servidor lee el suministro, el símbolo y los decimales del contrato
        configurado. Sin clave, el panel queda apagado y el juego sigue funcionando con
        normalidad.</p>
        <table class="tabla">
          <tbody>
            <tr><th>Variable</th><td><code>POLYGONSCAN_API_KEY</code></td></tr>
            <tr><th>Contrato</th><td><code>POLYGON_CONTRATO</code></td></tr>
            <tr><th>Red</th><td>Polygon mainnet (137)</td></tr>
          </tbody>
        </table>
      </div>
    </div>`;
}

// --- administración --------------------------------------------------------

function tablaPendientes(solicitudes, tipo) {
  if (!solicitudes.length) return '<p class="vacio">Nada pendiente.</p>';
  return `
    <table class="tabla">
      <thead><tr><th>#</th><th>Jugador</th><th>Método</th><th class="num">Monto</th><th>Acciones</th></tr></thead>
      <tbody>
        ${solicitudes
          .map(
            (solicitud) => `
          <tr>
            <td>${solicitud.id}</td>
            <td>${escapar(solicitud.usuario)}</td>
            <td>${METODOS[solicitud.metodo] || escapar(solicitud.metodo)}</td>
            <td class="num">${formatear(solicitud.centimos)}</td>
            <td>
              <button class="boton boton-verde" type="button" data-tipo="${tipo}" data-id="${solicitud.id}" data-accion="aprobar">Aprobar</button>
              <button class="boton boton-peligro" type="button" data-tipo="${tipo}" data-id="${solicitud.id}" data-accion="rechazar">Rechazar</button>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

async function pintarAdmin() {
  if (!estado.usuario || estado.usuario.rol !== "admin") {
    throw new Error("Solo la administración puede ver esta sección.");
  }
  const [resumen, usuarios, solicitudes] = await Promise.all([
    pedir("GET", "/api/admin/resumen"),
    pedir("GET", "/api/admin/usuarios"),
    pedir("GET", "/api/admin/solicitudes"),
  ]);
  const datos = resumen.resumen;

  vista.innerHTML = `
    <section class="titulo-seccion"><h2>Administración</h2><span class="insignia">Solo admin</span></section>
    <div class="metricas">
      <div class="metrica"><small>Usuarios</small><strong>${datos.usuarios}</strong></div>
      <div class="metrica"><small>Partidas</small><strong>${datos.partidas}</strong></div>
      <div class="metrica"><small>Botes jugados</small><strong>${formatear(datos.botes_cents)}</strong></div>
      <div class="metrica"><small>Premios pagados</small><strong>${formatear(datos.premios_cents)}</strong></div>
      <div class="metrica"><small>Margen de la app</small><strong>${formatear(datos.app_cents)}</strong></div>
      <div class="metrica"><small>Pendientes</small><strong>${datos.ingresos_pendientes + datos.retiros_pendientes}</strong></div>
    </div>
    <div class="rejilla-dos">
      <div class="tarjeta">
        <h2>Ingresos pendientes</h2>
        ${tablaPendientes(solicitudes.ingresos, "ingresos")}
      </div>
      <div class="tarjeta">
        <h2>Retiros pendientes</h2>
        ${tablaPendientes(solicitudes.retiros, "retiros")}
      </div>
    </div>
    <div class="tarjeta" style="margin-top:20px">
      <h2>Jugadores</h2>
      <table class="tabla">
        <thead><tr><th>#</th><th>Nombre</th><th>Correo</th><th>Rol</th><th>Alta</th></tr></thead>
        <tbody>
          ${usuarios.usuarios
            .map(
              (usuario) => `
            <tr>
              <td>${usuario.id}</td>
              <td>${escapar(usuario.nombre)}</td>
              <td>${escapar(usuario.email)}</td>
              <td>${escapar(usuario.rol)}</td>
              <td>${escapar(usuario.creado_en.slice(0, 10))}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>`;

  vista.querySelectorAll("[data-accion]").forEach((boton) => {
    boton.addEventListener("click", async () => {
      const { tipo, id, accion } = boton.dataset;
      try {
        await pedir("POST", `/api/admin/${tipo}/${id}`, { accion });
        avisar(`Solicitud ${accion === "aprobar" ? "aprobada" : "rechazada"}.`, "bueno");
        await pintarAdmin();
      } catch (error) {
        avisar(error.message, "malo");
      }
    });
  });
}

// --- acceso ----------------------------------------------------------------

const dialogo = $("#dialogo-acceso");
let modoAcceso = "entrar";

function abrirAcceso(modo = "entrar") {
  modoAcceso = modo;
  const registro = modo === "registro";
  $("#acceso-titulo").textContent = registro ? "Crear cuenta" : "Entrar";
  $("#campo-nombre").hidden = !registro;
  $("#acceso-enviar").textContent = registro ? "Crear cuenta" : "Entrar";
  $("#acceso-cambiar").textContent = registro ? "Ya tengo cuenta" : "Crear cuenta";
  $("#acceso-error").hidden = true;
  if (!dialogo.open) dialogo.showModal();
  dialogo.querySelector('input[name="email"]').focus();
}

$("#btn-entrar").addEventListener("click", () => abrirAcceso("entrar"));
$("#acceso-cambiar").addEventListener("click", () => abrirAcceso(modoAcceso === "entrar" ? "registro" : "entrar"));
$("#acceso-cerrar").addEventListener("click", () => dialogo.close());

$("#form-acceso").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const datos = new FormData(evento.target);
  const cuerpo = { email: datos.get("email"), clave: datos.get("clave") };
  if (modoAcceso === "registro") cuerpo.nombre = datos.get("nombre");
  try {
    const respuesta = await pedir(
      "POST",
      modoAcceso === "registro" ? "/api/registro" : "/api/entrar",
      cuerpo
    );
    estado.usuario = respuesta.usuario;
    estado.saldo = respuesta.saldo;
    pintarSesion();
    dialogo.close();
    evento.target.reset();
    avisar(`Hola, ${respuesta.usuario.nombre}.`, "bueno");
    navegar();
  } catch (error) {
    const parrafo = $("#acceso-error");
    parrafo.textContent = error.message;
    parrafo.hidden = false;
  }
});

$("#btn-salir").addEventListener("click", async () => {
  try {
    await pedir("POST", "/api/salir");
  } catch {
    /* la sesión local se limpia igual */
  }
  estado.usuario = null;
  estado.saldo = 0;
  pintarSesion();
  location.hash = "#/";
  navegar();
});

window.addEventListener("hashchange", navegar);

(async () => {
  await cargarSesion();
  await navegar();
})();
