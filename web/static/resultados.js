// Página de resultados: medias de todas las ejecuciones guardadas en la base de datos.

const $ = (id) => document.getElementById(id);
const color = (nombre) => getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();
const MAX_PROCESOS = Number(document.body.dataset.maxProcesos);
const HILOS = Number(document.body.dataset.hilos);

// Números en formato español: 3,84
const num = (x, decimales = 2) =>
  x === null || x === undefined ? "—"
    : Number(x).toLocaleString("es-ES", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });

let graficas = {};

// Plugin pequeño de Chart.js: escribe el valor encima de cada punto o barra
// del primer conjunto de datos (para leerlo sin pasar el ratón).
const etiquetasDeValor = {
  id: "etiquetasDeValor",
  afterDatasetsDraw(grafica, _args, opciones) {
    const { ctx } = grafica;
    const meta = grafica.getDatasetMeta(0);
    ctx.save();
    ctx.fillStyle = color("--texto");
    ctx.font = "600 13px system-ui, sans-serif";
    ctx.textAlign = "center";
    meta.data.forEach((elemento, i) => {
      const valor = grafica.data.datasets[0].data[i];
      if (valor === null || valor === undefined) return;
      ctx.fillText(num(valor, opciones.decimales ?? 2) + (opciones.sufijo || ""), elemento.x, elemento.y - 10);
    });
    ctx.restore();
  },
};

function crearGraficas() {
  if (!window.Chart || graficas.speedup) return;
  Chart.defaults.color = color("--texto-2");
  Chart.defaults.borderColor = color("--rejilla");
  Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  const etiquetas = Array.from({ length: MAX_PROCESOS }, (_, i) => String(i + 1));
  const ideal = etiquetas.map(Number);

  graficas.speedup = new Chart($("grafica-speedup"), {
    type: "line",
    data: { labels: etiquetas, datasets: [
      { label: "Medido (media)", data: [], borderColor: color("--serie-1"), backgroundColor: color("--serie-1"),
        borderWidth: 2, pointRadius: 6 },
      { label: "Ideal (speedup = nº de procesos)", data: ideal, borderColor: color("--ideal"),
        borderWidth: 2, borderDash: [6, 4], pointRadius: 0 },
    ] },
    options: { animation: false, maintainAspectRatio: false, responsive: true,
               interaction: { mode: "index", intersect: false },
               layout: { padding: { top: 20, left: 16, right: 24 } },
               plugins: { etiquetasDeValor: { decimales: 2 } },
               scales: { x: { title: { display: true, text: "nº de procesos" } },
                         y: { beginAtZero: true, max: MAX_PROCESOS + 0.5,
                              title: { display: true, text: "speedup" } } } },
    plugins: [etiquetasDeValor],
  });

  graficas.tiempos = new Chart($("grafica-tiempos"), {
    type: "bar",
    data: { labels: ["Secuencial", `${HILOS} hilos`, `${MAX_PROCESOS} procesos`],
            datasets: [{ label: "Tiempo medio (s)", data: [], backgroundColor: color("--serie-1"),
                         borderRadius: 4, maxBarThickness: 72 }] },
    options: { animation: false, maintainAspectRatio: false, responsive: true,
               layout: { padding: { top: 20 } },
               plugins: { legend: { display: false }, etiquetasDeValor: { decimales: 2, sufijo: " s" } },
               scales: { y: { beginAtZero: true, title: { display: true, text: "segundos" } } } },
    plugins: [etiquetasDeValor],
  });
}

function pintar(r) {
  const p = r.procesos;
  const pMax = p[String(MAX_PROCESOS)];

  // Resumen en grande
  $("speedup-procesos").textContent = pMax ? num(pMax.speedup_medio) + "×" : "—";
  $("speedup-hilos").textContent = r.hilos ? num(r.hilos.speedup_medio) + "×" : "—";
  $("tiempos").textContent = r.secuencial && pMax
    ? `${num(r.secuencial.tiempo_medio, 1)} s → ${num(pMax.tiempo_medio, 1)} s` : "—";
  $("base-datos").textContent = r.total_ejecuciones
    ? `Basado en ${r.total_ejecuciones} ejecuciones de ${r.benchmarks} benchmarks` +
      (pMax ? ` (${pMax.ejecuciones} con ${MAX_PROCESOS} procesos).` : ".")
    : "Todavía no hay ejecuciones: lanza un benchmark.";

  // Aviso si faltan N
  const faltan = r.faltan_procesos;
  $("aviso-faltan").hidden = faltan.length === 0;
  if (faltan.length) {
    $("texto-faltan").textContent =
      `No hay ninguna ejecución con ${faltan.join(", ")} proceso${faltan.length > 1 || faltan[0] > 1 ? "s" : ""}. ` +
      `Un barrido ejecuta 1, 2, 3 y ${MAX_PROCESOS} procesos (unos 30 s); mejor 2 o 3 barridos para tener medias.`;
  }

  // Ley de Amdahl: S = 1 / (f + (1 - f) / N)  =>  f = (1/S - 1/N) / (1 - 1/N)
  if (pMax) {
    const S = pMax.speedup_medio, N = MAX_PROCESOS;
    const f = Math.max(0, (1 / S - 1 / N) / (1 - 1 / N));
    $("fraccion-serie").textContent = num(f * 100, 1) + " %";
    $("eficiencia").textContent = num((S / N) * 100, 0) + " %";
  }
  const temps = [r.secuencial, r.hilos, ...Object.values(p)].filter(Boolean).map((f) => f.temp_max).filter((t) => t !== null);
  $("temp-max").textContent = temps.length ? num(Math.max(...temps), 1) + " °C" : "—";

  // Tabla
  const filas = [["Secuencial", r.secuencial], ["Hilos", r.hilos],
                 ...Object.entries(p).map(([n, f]) => [`Procesos`, f, Number(n)])];
  $("tabla-resultados").innerHTML = filas.map(([nombre, f, n]) => {
    const trab = f ? f.n_trabajadores : n;
    if (!f) return `<tr><td>${nombre}</td><td class="num">${trab}</td><td class="num">0</td>` +
                   `<td colspan="4" class="secundario">sin datos</td></tr>`;
    const eficiencia = nombre === "Secuencial" ? "—" : num((f.speedup_medio / trab) * 100, 0) + " %";
    return `<tr><td>${nombre}</td><td class="num">${trab}</td><td class="num">${f.ejecuciones}</td>
      <td class="num">${num(f.tiempo_medio, 2)} s</td><td class="num">${num(f.speedup_medio)}</td>
      <td class="num">${num(f.speedup_min)} – ${num(f.speedup_max)}</td><td class="num">${eficiencia}</td></tr>`;
  }).join("");

  // Gráficas
  crearGraficas();
  if (!graficas.speedup) return;
  graficas.speedup.data.datasets[0].data =
    graficas.speedup.data.labels.map((n) => (p[n] ? p[n].speedup_medio : null));
  graficas.speedup.update();
  graficas.tiempos.data.datasets[0].data =
    [r.secuencial, r.hilos, pMax].map((f) => (f ? f.tiempo_medio : null));
  graficas.tiempos.update();
}

async function actualizar() {
  try {
    const respuesta = await fetch("/api/resultados");
    pintar(await respuesta.json());
  } catch (e) {
    $("base-datos").textContent = "No se pudo contactar con la Pi.";
  }
}

$("boton-barrido").onclick = async () => {
  const respuesta = await fetch("/api/barrido", { method: "POST" });
  const datos = await respuesta.json();
  $("mensaje-barrido").textContent = respuesta.ok
    ? "Barrido lanzado: tarda unos 30 s. La página se actualiza sola."
    : datos.mensaje;
};

actualizar();
setInterval(actualizar, 5000);
