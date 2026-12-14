"use strict";

// MeteoMonitor — interfaz de una sola página (JS sin librerías, salvo Chart.js).
// Los datos de la API se insertan siempre con textContent (nunca innerHTML).

const $ = (selector) => document.querySelector(selector);
const state = {
  dashboard: [], cities: [], selectedId: null, chart: null,
  refreshing: false, refreshPending: false, messageTimer: null,
};

// ---------- Utilidades ----------

/** Crea un elemento: props admite class, text, onXXX (eventos) y atributos. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

/** Llama a la API; ante cualquier fallo lanza un Error con un mensaje breve en español. */
async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("No se pudo conectar con el servidor.");
  }
  if (response.status === 204) return null;
  let data = null;
  try {
    data = await response.json();
  } catch {
    // respuesta sin JSON: se usa el mensaje genérico de abajo
  }
  if (!response.ok) throw new Error((data && data.error) || `Error ${response.status} del servidor.`);
  return data;
}

function postJson(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function showMessage(text) {
  const box = $("#message");
  box.textContent = text;
  box.hidden = false;
  clearTimeout(state.messageTimer);
  state.messageTimer = setTimeout(() => { box.hidden = true; }, 8000);
}

/** HH:MM en la zona horaria de la ciudad (si la zona no es válida, la del navegador). */
function formatTime(unixSeconds, timeZone) {
  const options = { hour: "2-digit", minute: "2-digit" };
  const date = new Date(unixSeconds * 1000);
  try {
    return new Intl.DateTimeFormat("es-ES", { ...options, timeZone }).format(date);
  } catch {
    return new Intl.DateTimeFormat("es-ES", options).format(date);
  }
}

const number = (value) => value.toLocaleString("es-ES", { maximumFractionDigits: 1 });

/** Ejecuta una acción de usuario mostrando cualquier error como mensaje en pantalla. */
async function guarded(action) {
  try {
    await action();
  } catch (error) {
    showMessage(error.message);
  }
}

// ---------- Panel ----------

function buildCard(item) {
  const { city, reading, offline, error } = item;
  const alerts = item.triggered_alerts;
  const select = () => { state.selectedId = city.id; renderCards(); guarded(loadHistory); };

  const card = el("article", {
    class: ["card", alerts.length ? "alerting" : "", city.id === state.selectedId ? "selected" : ""].join(" ").trim(),
    tabindex: "0",
    role: "button",
    "aria-label": `Ver la gráfica de ${city.name}`,
    onclick: select,
    onkeydown: (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } },
  });

  card.append(
    el("div", { class: "card-head" },
      el("div", {},
        el("h3", { text: city.name }),
        el("p", { class: "muted", text: [city.admin1, city.country].filter(Boolean).join(", ") })),
      el("button", {
        type: "button", class: "secondary", text: "Eliminar", "aria-label": `Eliminar ${city.name}`,
        onclick: (event) => { event.stopPropagation(); guarded(() => removeCity(city)); },
      })),
  );

  if (!reading) {
    card.append(el("p", { class: "warn", text: error || "Sin datos disponibles para esta ciudad." }));
  } else {
    const time = formatTime(reading.observed_at, city.timezone);
    const metric = (label, value) => [el("dt", { text: label }), el("dd", { text: value })];
    card.append(
      el("p", { class: "sky", text: reading.weather_text }),
      el("dl", { class: "metrics" },
        ...metric("Temperatura", `${number(reading.temperature)} °C`),
        ...metric("Sensación térmica", `${number(reading.apparent_temperature)} °C`),
        ...metric("Humedad", `${number(reading.humidity)} %`),
        ...metric("Viento", `${number(reading.wind_speed)} km/h`)),
      el("p", { class: "muted", text: `Lectura de las ${time} (hora local)` }),
    );
    if (offline) card.append(el("p", { class: "warn", text: `Sin conexión, datos de ${time}` }));
  }

  if (alerts.length) {
    card.append(el("ul", { class: "alerts" }, ...alerts.map((alert) => el("li", { text: alert.text }))));
  }
  return card;
}

function renderCards() {
  const items = state.dashboard || [];
  $("#cards").replaceChildren(...items.map(buildCard));
  $("#cards-empty").hidden = items.length > 0;
}

async function loadDashboard() {
  state.dashboard = await api("/api/dashboard");
  state.cities = state.dashboard.map((item) => item.city);
  if (state.selectedId !== null && !state.cities.some((city) => city.id === state.selectedId)) {
    state.selectedId = null; // la ciudad seleccionada ya no existe
  }
  renderCards();
  renderCityOptions();
  $("#updated").textContent = `Actualizado a las ${new Date().toLocaleTimeString("es-ES")}`;
}

async function removeCity(city) {
  if (!window.confirm(`¿Eliminar ${city.name} de las favoritas?`)) return;
  await api(`/api/cities/${city.id}`, { method: "DELETE" });
  await refresh();
}

// ---------- Gráfica ----------

function hideChart() {
  if (state.chart) { state.chart.destroy(); state.chart = null; }
  $("#chart-section").hidden = true;
}

async function loadHistory() {
  const city = state.cities.find((c) => c.id === state.selectedId);
  if (!city) { hideChart(); return; }
  if (typeof Chart === "undefined") throw new Error("No se pudo cargar la librería de gráficas.");

  const readings = await api(`/api/cities/${city.id}/history?hours=24`);
  const labels = readings.map((r) => formatTime(r.observed_at, city.timezone));
  const data = readings.map((r) => r.temperature);

  $("#chart-title").textContent = `Temperatura en ${city.name}, últimas 24 h`;
  $("#chart-note").hidden = readings.length >= 2;
  $("#chart-section").hidden = false;

  if (state.chart) {
    state.chart.data.labels = labels;
    state.chart.data.datasets[0].data = data;
    state.chart.update("none");
    return;
  }
  state.chart = new Chart($("#chart"), {
    type: "line",
    data: { labels, datasets: [{ label: "Temperatura (°C)", data, borderColor: "#1f6feb", backgroundColor: "#1f6feb33", fill: true, tension: 0.3, pointRadius: 2 }] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { title: { display: true, text: "°C" } }, x: { ticks: { maxTicksLimit: 8 } } },
    },
  });
}

// ---------- Búsqueda ----------

async function search(event) {
  event.preventDefault();
  const query = $("#search-input").value.trim();
  const note = $("#search-note");
  const results = await api(`/api/cities/search?q=${encodeURIComponent(query)}`);
  note.hidden = results.length > 0;
  note.textContent = "Sin resultados.";
  $("#search-results").replaceChildren(...results.map((city) => {
    const button = el("button", { type: "button", text: "Añadir" });
    button.addEventListener("click", () => guarded(async () => {
      button.disabled = true;
      try {
        await postJson("/api/cities", city);
      } finally {
        button.disabled = false;
      }
      $("#search-results").replaceChildren(); // ya añadida: se limpia la lista
      await refresh();
    }));
    const label = [city.name, city.admin1, city.country].filter(Boolean).join(", ");
    return el("li", {}, el("span", { text: label }), button);
  }));
}

// ---------- Alertas ----------

function renderCityOptions() {
  const select = $("#alert-city");
  const previous = select.value;
  select.replaceChildren(
    el("option", { value: "", text: "Todas las ciudades" }),
    ...state.cities.map((city) => el("option", { value: String(city.id), text: city.name })),
  );
  select.value = state.cities.some((city) => String(city.id) === previous) ? previous : "";
}

async function loadRules() {
  const rules = await api("/api/alerts");
  const cityName = (id) => (state.cities.find((c) => c.id === id) || {}).name || `ciudad ${id}`;
  $("#rules").replaceChildren(...rules.map((rule) => el("li", {},
    el("span", { text: `${rule.text} — ${rule.city_id === null ? "todas las ciudades" : cityName(rule.city_id)}` }),
    el("button", {
      type: "button", class: "secondary", text: "Eliminar", "aria-label": `Eliminar la regla ${rule.text}`,
      onclick: () => guarded(async () => { await api(`/api/alerts/${rule.id}`, { method: "DELETE" }); await refresh(); }),
    }))));
  $("#rules-empty").hidden = rules.length > 0;
}

async function addRule(event) {
  event.preventDefault();
  const city = $("#alert-city").value;
  await postJson("/api/alerts", {
    metric: $("#alert-metric").value,
    operator: $("#alert-operator").value,
    threshold: Number($("#alert-threshold").value),
    city_id: city === "" ? null : Number(city),
  });
  await refresh();
}

// ---------- Refresco y arranque ----------

/** Recarga panel, reglas y gráfica seleccionada sin recrear la página. */
async function refresh() {
  if (state.refreshing) { state.refreshPending = true; return; } // se repite al terminar
  state.refreshing = true;
  try {
    do {
      state.refreshPending = false;
      await loadDashboard();
      await loadRules();
      await loadHistory();
    } while (state.refreshPending);
  } finally {
    state.refreshing = false;
  }
}

async function init() {
  $("#search-form").addEventListener("submit", (event) => guarded(() => search(event)));
  $("#alert-form").addEventListener("submit", (event) => guarded(() => addRule(event)));

  let refreshSeconds = 300;
  await guarded(async () => {
    const status = await api("/api/status");
    refreshSeconds = status.refresh_seconds;
    $("#demo-badge").hidden = !status.demo;
  });
  await guarded(refresh);
  setInterval(() => guarded(refresh), refreshSeconds * 1000);
}

init();
