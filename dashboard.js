// Crime Data Visualization Platform — dashboard client logic
// Talks only to this app's own /api/* endpoints (see api/routes.py).

const state = {
  page: 1,
  perPage: 12,
  charts: {},
  map: null,
  heatLayer: null,
};

function currentFilters() {
  const params = new URLSearchParams();
  const startDate = document.getElementById("start-date").value;
  const endDate = document.getElementById("end-date").value;
  const crimeType = document.getElementById("crime-type").value;
  const neighborhood = document.getElementById("neighborhood").value;
  const category = document.getElementById("category").value;

  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  if (crimeType) params.set("crime_type", crimeType);
  if (neighborhood) params.set("neighborhood", neighborhood);
  if (category) params.set("category", category);
  return params;
}

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Request failed: ${url}`);
  return res.json();
}

async function loadFilterOptions() {
  const meta = await fetchJSON("/api/meta/filters");
  const typeSelect = document.getElementById("crime-type");
  const neighSelect = document.getElementById("neighborhood");
  const forecastType = document.getElementById("forecast-type");

  meta.crime_types.forEach(t => {
    typeSelect.appendChild(new Option(t, t));
    forecastType.appendChild(new Option(t, t));
  });
  meta.neighborhoods.forEach(n => neighSelect.appendChild(new Option(n, n)));

  if (meta.min_date) document.getElementById("start-date").min = meta.min_date;
  if (meta.max_date) document.getElementById("end-date").max = meta.max_date;
}

async function loadIntegrity() {
  const badge = document.getElementById("integrity-badge");
  try {
    const data = await fetchJSON("/api/system/integrity");
    badge.textContent = data.status === "OK"
      ? `Data integrity OK — ${data.total_records.toLocaleString()} records`
      : `Data integrity: ${data.issues.join("; ")}`;
    badge.className = "badge " + (data.status === "OK" ? "ok" : "warn");
  } catch (e) {
    badge.textContent = "Integrity check unavailable";
  }
}

async function loadKPIs() {
  const data = await fetchJSON(`/api/stats/summary?${currentFilters()}`);
  document.getElementById("kpi-total").textContent = data.total_records.toLocaleString();
  document.getElementById("kpi-arrest-rate").textContent = `${Math.round(data.arrest_rate * 100)}%`;
  document.getElementById("kpi-severity").textContent = data.avg_severity;
  document.getElementById("kpi-top-type").textContent = data.top_crime_type || "–";
  document.getElementById("kpi-top-area").textContent = data.top_neighborhood || "–";
}

function destroyChart(key) {
  if (state.charts[key]) {
    state.charts[key].destroy();
    delete state.charts[key];
  }
}

const palette = ["#4f8cff", "#ff6b6b", "#34d399", "#fbbf24", "#a78bfa", "#f472b6", "#60a5fa", "#f97316", "#2dd4bf", "#c084fc"];

async function loadTrendChart() {
  const data = await fetchJSON(`/api/stats/by_time?granularity=month&${currentFilters()}`);
  destroyChart("trend");
  const ctx = document.getElementById("chart-trend");
  state.charts.trend = new Chart(ctx, {
    type: "line",
    data: {
      labels: data.map(d => d.period),
      datasets: [{
        label: "Incidents / month",
        data: data.map(d => d.count),
        borderColor: "#4f8cff",
        backgroundColor: "rgba(79,140,255,0.15)",
        fill: true,
        tension: 0.3,
      }],
    },
    options: baseChartOptions(),
  });
}

async function loadTypeChart() {
  const data = await fetchJSON(`/api/stats/by_type?${currentFilters()}`);
  destroyChart("type");
  state.charts.type = new Chart(document.getElementById("chart-type"), {
    type: "bar",
    data: {
      labels: data.map(d => d.crime_type),
      datasets: [{ label: "Incidents", data: data.map(d => d.count), backgroundColor: palette }],
    },
    options: baseChartOptions(),
  });
}

async function loadNeighborhoodChart() {
  const data = await fetchJSON(`/api/stats/by_neighborhood?${currentFilters()}`);
  destroyChart("neighborhood");
  state.charts.neighborhood = new Chart(document.getElementById("chart-neighborhood"), {
    type: "doughnut",
    data: {
      labels: data.map(d => d.neighborhood),
      datasets: [{ data: data.map(d => d.count), backgroundColor: palette }],
    },
    options: { plugins: { legend: { labels: { color: "#e6e9f2" } } } },
  });
}

async function loadHourChart() {
  const data = await fetchJSON(`/api/stats/by_time?granularity=hour&${currentFilters()}`);
  destroyChart("hour");
  state.charts.hour = new Chart(document.getElementById("chart-hour"), {
    type: "bar",
    data: {
      labels: data.map(d => `${d.hour}:00`),
      datasets: [{ label: "Incidents", data: data.map(d => d.count), backgroundColor: "#a78bfa" }],
    },
    options: baseChartOptions(),
  });
}

function baseChartOptions() {
  return {
    responsive: true,
    plugins: { legend: { labels: { color: "#e6e9f2" } } },
    scales: {
      x: { ticks: { color: "#93a0bd" }, grid: { color: "#262e42" } },
      y: { ticks: { color: "#93a0bd" }, grid: { color: "#262e42" }, beginAtZero: true },
    },
  };
}

async function loadHeatmap() {
  const data = await fetchJSON(`/api/geo/heatmap?limit=3000&${currentFilters()}`);
  if (!state.map) {
    state.map = L.map("map").setView([39.7817, -89.6501], 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(state.map);
  }
  if (state.heatLayer) state.map.removeLayer(state.heatLayer);
  const points = data.map(d => [d.lat, d.lon, Math.min(d.weight / 5, 1)]);
  state.heatLayer = L.heatLayer(points, { radius: 18, blur: 22, maxZoom: 14 }).addTo(state.map);
}

async function loadForecast() {
  const crimeType = document.getElementById("forecast-type").value;
  const horizon = document.getElementById("forecast-horizon").value;
  const params = new URLSearchParams();
  if (crimeType) params.set("crime_type", crimeType);
  params.set("horizon", horizon);

  const data = await fetchJSON(`/api/predict/forecast?${params}`);
  const label = document.getElementById("trend-label");
  if (data.trend_label) {
    label.textContent = `Trend: ${data.trend_label}`;
    label.className = `trend-tag ${data.trend_label}`;
  } else {
    label.textContent = data.note || "";
    label.className = "trend-tag";
  }

  const historyLabels = data.history.map(h => h.period);
  const historyValues = data.history.map(h => h.count);
  const forecastLabels = data.forecast.map(f => f.period);
  const forecastValues = data.forecast.map(f => f.predicted_count);

  const labels = [...historyLabels, ...forecastLabels];
  const historySeries = [...historyValues, ...new Array(forecastLabels.length).fill(null)];
  const forecastSeries = [...new Array(Math.max(historyValues.length - 1, 0)).fill(null),
                            historyValues[historyValues.length - 1] ?? null,
                            ...forecastValues];

  destroyChart("forecast");
  state.charts.forecast = new Chart(document.getElementById("chart-forecast"), {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Actual", data: historySeries, borderColor: "#4f8cff", backgroundColor: "rgba(79,140,255,0.1)", tension: 0.3, spanGaps: false },
        { label: "Forecast", data: forecastSeries, borderColor: "#ff6b6b", borderDash: [6, 4], backgroundColor: "rgba(255,107,107,0.1)", tension: 0.3, spanGaps: false },
      ],
    },
    options: baseChartOptions(),
  });
}

async function loadAnomalies() {
  const data = await fetchJSON(`/api/predict/anomalies?${currentFilters()}`);
  const container = document.getElementById("anomaly-list");
  container.innerHTML = "";
  if (!data.anomalies || data.anomalies.length === 0) {
    container.textContent = "No significant anomalies detected for the current filters.";
    return;
  }
  data.anomalies.slice(0, 15).forEach(a => {
    const row = document.createElement("div");
    row.className = "anomaly-row";
    row.innerHTML = `<span>${a.date} — ${a.count} incidents (expected ~${a.expected ?? "n/a"})</span><span class="z">z=${a.z_score}</span>`;
    container.appendChild(row);
  });
}

async function loadTable() {
  const params = currentFilters();
  params.set("page", state.page);
  params.set("per_page", state.perPage);
  const data = await fetchJSON(`/api/crimes?${params}`);
  const tbody = document.querySelector("#records-table tbody");
  tbody.innerHTML = "";
  data.results.forEach(r => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${r.date}</td><td>${r.time}</td><td>${r.crime_type}</td><td>${r.category}</td><td>${r.neighborhood}</td><td>${r.severity}</td><td>${r.arrest_made ? "Yes" : "No"}</td>`;
    tbody.appendChild(tr);
  });
  const totalPages = Math.max(1, Math.ceil(data.total / state.perPage));
  document.getElementById("page-info").textContent = `Page ${state.page} of ${totalPages}`;
  document.getElementById("prev-page").disabled = state.page <= 1;
  document.getElementById("next-page").disabled = state.page >= totalPages;
}

async function refreshAll() {
  await Promise.all([
    loadKPIs(),
    loadTrendChart(),
    loadTypeChart(),
    loadNeighborhoodChart(),
    loadHourChart(),
    loadHeatmap(),
    loadAnomalies(),
    loadTable(),
  ]);
  await loadForecast();
}

function wireEvents() {
  document.getElementById("apply-filters").addEventListener("click", () => {
    state.page = 1;
    refreshAll();
  });
  document.getElementById("reset-filters").addEventListener("click", () => {
    document.querySelectorAll("#filters input, #filters select").forEach(el => el.value = "");
    state.page = 1;
    refreshAll();
  });
  document.getElementById("forecast-type").addEventListener("change", loadForecast);
  document.getElementById("forecast-horizon").addEventListener("change", loadForecast);
  document.getElementById("prev-page").addEventListener("click", () => {
    if (state.page > 1) { state.page -= 1; loadTable(); }
  });
  document.getElementById("next-page").addEventListener("click", () => {
    state.page += 1; loadTable();
  });
}

(async function init() {
  wireEvents();
  await loadIntegrity();
  await loadFilterOptions();
  await refreshAll();
})();
