// =========================================================================
// GISEle Local — frontend
// =========================================================================

const FEEDER_PALETTE = [
  "#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6",
  "#1abc9c", "#e67e22", "#34495e", "#16a085", "#c0392b",
];
const CONDUCTOR_WEIGHT = {
  "NAYY 4x50 SE": 2,
  "NAVY 4x70 SE": 3,
  "NAYY 4x120 SE": 5,
  "NAYY 4x150 SE": 7,
};

const LAYER_ICONS = {
  loads: "📍",
  substation: "⚡",
  roads: "🛣️",
  buildings: "🏘️",
  study_area: "📐",
};

const LAYER_LABELS = {
  loads: "Loads",
  substation: "Substation",
  roads: "Roads",
  buildings: "Buildings",
  study_area: "Study area",
};

// state
let map, layerControl;
const inputLayers = {};
const resultLayers = {};

const $ = (id) => document.getElementById(id);

// =========================================================================
// Map
// =========================================================================
function initMap() {
  map = L.map("map").setView([2.78, 32.30], 15);
  const osm = L.tileLayer(
    "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 19, attribution: "© OpenStreetMap" }
  ).addTo(map);
  const sat = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "© Esri" }
  );
  layerControl = L.control
    .layers({ OpenStreetMap: osm, Satellite: sat }, {}, { collapsed: false })
    .addTo(map);
}

// =========================================================================
// Inputs
// =========================================================================
async function loadInputs() {
  setStatus("Loading inputs...", "running");
  try {
    const res = await fetch("/api/inputs");
    const data = await res.json();

    // Populate the Data tab cards
    renderDataCards(data);

    // Study area
    const sa = data.study_area && data.study_area.geojson;
    if (sa && sa.features) {
      inputLayers.studyArea = L.geoJSON(sa, {
        style: { color: "#9ca3af", weight: 1, fill: false, dashArray: "5,4" },
      });
      layerControl.addOverlay(inputLayers.studyArea, "Study area");
    }

    // Buildings
    const bg = data.buildings && data.buildings.geojson;
    if (bg && bg.features) {
      inputLayers.buildings = L.geoJSON(bg, {
        style: {
          color: "#d4a574",
          weight: 0.5,
          fillColor: "#fef3c7",
          fillOpacity: 0.45,
        },
      });
      layerControl.addOverlay(inputLayers.buildings, "Buildings");
    }

    // Roads
    const rd = data.roads && data.roads.geojson;
    if (rd && rd.features) {
      inputLayers.roads = L.geoJSON(rd, {
        style: { color: "#6b7280", weight: 2 },
      }).addTo(map);
      layerControl.addOverlay(inputLayers.roads, "Roads");
    }

    // Loads
    const ld = data.loads && data.loads.geojson;
    if (ld && ld.features) {
      inputLayers.loads = L.geoJSON(ld, {
        pointToLayer: (f, latlng) => {
          const p = f.properties["P [kW]"] || 0;
          return L.circleMarker(latlng, {
            radius: Math.max(3, Math.sqrt(p) * 1.5),
            color: "#1e40af",
            fillColor: "#3b82f6",
            fillOpacity: 0.65,
            weight: 1,
          });
        },
        onEachFeature: (f, layer) => {
          const p = f.properties;
          layer.bindPopup(
            `<b>Load</b><br>` +
              `P: ${(p["P [kW]"] || 0).toFixed(2)} kW<br>` +
              `SS: ${p.SS || "—"}`
          );
        },
      }).addTo(map);
      layerControl.addOverlay(inputLayers.loads, "Loads");
      const b = inputLayers.loads.getBounds();
      if (b.isValid()) map.fitBounds(b, { padding: [40, 40] });
    }

    // Substation
    const ss = data.substation && data.substation.geojson;
    if (ss && ss.features) {
      inputLayers.substation = L.geoJSON(ss, {
        pointToLayer: (f, latlng) =>
          L.marker(latlng, {
            icon: L.divIcon({
              html:
                '<svg width="28" height="28" viewBox="0 0 28 28">' +
                '<polygon points="14,2 17,11 26,11 19,17 22,26 14,20 6,26 9,17 2,11 11,11" ' +
                'fill="#ef4444" stroke="#7f1d1d" stroke-width="1"/></svg>',
              className: "",
              iconSize: [28, 28],
              iconAnchor: [14, 14],
            }),
          }).bindPopup("<b>Substation</b><br>LV root node"),
      }).addTo(map);
      layerControl.addOverlay(inputLayers.substation, "Substation");
    }
    setStatus("Inputs visible on the map. Click 'Run pipeline' to design the network.", "");
  } catch (e) {
    setStatus("Failed to load inputs: " + e.message, "error");
  }
}

function renderDataCards(data) {
  const container = $("data-cards");
  if (!container) return;
  const cards = Object.keys(LAYER_LABELS)
    .filter((k) => data[k])
    .map((k) => {
      const layer = data[k];
      const features = layer.geojson && layer.geojson.features;
      const count = features ? features.length : 0;
      const icon = LAYER_ICONS[k] || "📁";
      const label = LAYER_LABELS[k];
      const desc = layer.description || "";
      const meta = layer.count_hint || `${count} features`;
      return `
        <div class="data-card">
          <div class="data-card-head">
            <span class="data-icon">${icon}</span>
            <div>
              <h4>${label}</h4>
              <div class="data-meta">${meta} · ${count} features loaded</div>
            </div>
          </div>
          <p>${desc}</p>
        </div>`;
    })
    .join("");
  container.innerHTML = cards;
}

// =========================================================================
// Results
// =========================================================================
function clearResultLayers() {
  for (const k of Object.keys(resultLayers)) {
    if (resultLayers[k]) {
      if (map.hasLayer(resultLayers[k])) map.removeLayer(resultLayers[k]);
      layerControl.removeLayer(resultLayers[k]);
    }
    delete resultLayers[k];
  }
}

function renderResultLayers(layers) {
  clearResultLayers();

  if (layers.steiner && layers.steiner.features) {
    resultLayers.steiner = L.geoJSON(layers.steiner, {
      style: {
        color: "#1e3a8a",
        weight: 1.5,
        dashArray: "3,4",
        opacity: 0.55,
      },
    });
    layerControl.addOverlay(resultLayers.steiner, "Steiner tree");
  }

  if (layers.feeders && layers.feeders.features) {
    resultLayers.feeders = L.geoJSON(layers.feeders, {
      style: (f) => {
        const fid = f.properties.Feeder ?? 0;
        const cond = f.properties.Conductor || "";
        return {
          color: FEEDER_PALETTE[fid % FEEDER_PALETTE.length],
          weight: CONDUCTOR_WEIGHT[cond] || 2,
          opacity: 0.92,
        };
      },
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindPopup(
          `<b>Feeder ${p.Feeder}</b><br>` +
            `Conductor: ${p.Conductor || "—"}<br>` +
            `Breaker: ${p["Breaker [A]"] || "—"} A<br>` +
            `I: ${(p["I [A]"] || 0).toFixed(1)} A<br>` +
            `P: ${(p["P [kW]"] || 0).toFixed(2)} kW<br>` +
            `Length: ${(p.length || 0).toFixed(1)} m`
        );
      },
    }).addTo(map);
    layerControl.addOverlay(resultLayers.feeders, "Feeders");
  }
}

function renderCharts(summary, layers) {
  // Conductor distribution
  const cd = summary.conductor_distribution || {};
  const condNames = Object.keys(cd);
  const condLenKm = condNames.map((k) => (cd[k] || 0) / 1000);
  Plotly.newPlot(
    "chart-conductors",
    [
      {
        x: condNames,
        y: condLenKm,
        type: "bar",
        marker: { color: ["#fbbf24", "#fb923c", "#f87171", "#dc2626"] },
        text: condLenKm.map((x) => x.toFixed(2)),
        textposition: "auto",
      },
    ],
    {
      yaxis: { title: "Length [km]" },
      margin: { t: 20, l: 60, r: 20, b: 60 },
    },
    { responsive: true, displaylogo: false }
  );

  // Voltage convergence
  const vp = summary.v_min_progression || [];
  Plotly.newPlot(
    "chart-vmin",
    [
      {
        x: vp.map((_, i) => i + 1),
        y: vp,
        type: "scatter",
        mode: "lines+markers",
        line: { color: "#2563eb", width: 2 },
        marker: { size: 8 },
      },
    ],
    {
      xaxis: { title: "Iteration" },
      yaxis: { title: "Vmin [pu]" },
      shapes: [
        {
          type: "line",
          x0: 1,
          x1: Math.max(vp.length, 1),
          y0: 0.95,
          y1: 0.95,
          line: { color: "#dc2626", dash: "dash", width: 2 },
        },
      ],
      margin: { t: 20, l: 60, r: 20, b: 50 },
    },
    { responsive: true, displaylogo: false }
  );

  // Per-feeder length
  if (layers.feeders && layers.feeders.features) {
    const byFeeder = {};
    layers.feeders.features.forEach((f) => {
      const fid = f.properties.Feeder ?? -1;
      const len = f.properties.length || 0;
      byFeeder[fid] = (byFeeder[fid] || 0) + len;
    });
    const feederIds = Object.keys(byFeeder).sort((a, b) => Number(a) - Number(b));
    const feederLensKm = feederIds.map((k) => byFeeder[k] / 1000);
    const colors = feederIds.map((k) => FEEDER_PALETTE[Number(k) % FEEDER_PALETTE.length]);
    Plotly.newPlot(
      "chart-feeders",
      [
        {
          x: feederLensKm,
          y: feederIds.map((k) => "Feeder " + k),
          type: "bar",
          orientation: "h",
          marker: { color: colors },
          text: feederLensKm.map((x) => x.toFixed(2)),
          textposition: "auto",
        },
      ],
      {
        xaxis: { title: "Length [km]" },
        margin: { t: 20, l: 100, r: 20, b: 50 },
      },
      { responsive: true, displaylogo: false }
    );
  }
}

function renderTables(layers, summary) {
  const cd = summary.conductor_distribution || {};
  let h = "<table><thead><tr><th>Conductor</th><th class='num'>Length [m]</th><th class='num'>Length [km]</th></tr></thead><tbody>";
  Object.entries(cd).forEach(([k, v]) => {
    h += `<tr><td>${k}</td><td class='num'>${v.toFixed(1)}</td><td class='num'>${(v / 1000).toFixed(3)}</td></tr>`;
  });
  h += "</tbody></table>";
  $("table-conductors").innerHTML = h;

  if (layers.feeders && layers.feeders.features) {
    const rows = layers.feeders.features.map((f) => f.properties);
    const keys = ["Feeder", "Conductor", "Breaker [A]", "I [A]", "P [kW]", "length"];
    let html = "<table><thead><tr>" +
      keys.map((k) => `<th>${k}</th>`).join("") +
      "</tr></thead><tbody>";
    rows.forEach((r) => {
      html +=
        "<tr>" +
        keys
          .map((k) => {
            const v = r[k];
            if (typeof v === "number") return `<td class='num'>${v.toFixed(2)}</td>`;
            return `<td>${v == null ? "" : v}</td>`;
          })
          .join("") +
        "</tr>";
    });
    html += "</tbody></table>";
    $("table-feeders").innerHTML = html;
  }
}

function updateSummary(summary) {
  $("m-status").textContent = summary.converged ? "Converged" : "Not converged";
  $("m-status").style.color = summary.converged ? "#15803d" : "#b91c1c";
  $("m-vmin").textContent = (summary.Vmin || 0).toFixed(3);
  $("m-len").textContent = ((summary.total_length_m || 0) / 1000).toFixed(2) + " km";
  $("m-iter").textContent = summary.n_iterations ?? "—";
  $("m-trafo").textContent = (summary.trafo_size_kVA || 0).toFixed(0) + " kVA";
}

function setStatus(msg, kind) {
  const el = $("status");
  el.textContent = msg;
  el.className = "status" + (kind ? " " + kind : "");
}

// =========================================================================
// Run
// =========================================================================
async function runPipeline() {
  const btn = $("run-btn");
  btn.disabled = true;
  btn.textContent = "Running...";
  setStatus("Routing the network and sizing conductors (1-3 min)...", "running");

  const params = {
    n_feeders: parseInt($("n_feeders").value, 10),
    CF: parseFloat($("CF").value),
    Vm_min: parseFloat($("Vm_min").value),
  };

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
    if (res.ok) {
      const r2 = await fetch("/api/results");
      const full = await r2.json();
      renderResultLayers(full.layers || {});
      renderCharts(full.summary || {}, full.layers || {});
      renderTables(full.layers || {}, full.summary || {});
      updateSummary(full.summary || {});
      $("log-output").textContent = full.log || "(no log)";
      setStatus("Run complete. See map and charts.", "success");
    } else {
      let data = {};
      try { data = await res.json(); } catch (e) {}
      $("log-output").textContent = data.log || "(no log captured)";
      setStatus("Error: " + (data.error || data.detail || `HTTP ${res.status}`), "error");
    }
  } catch (e) {
    setStatus("Request failed: " + e.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Run pipeline";
  }
}

// =========================================================================
// Tabs
// =========================================================================
function activateTab(tabId) {
  document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
  document.querySelectorAll(".tab-content").forEach((x) => x.classList.remove("active"));
  const tabBtn = document.querySelector(`.tab[data-tab="${tabId}"]`);
  const tabSec = $(`tab-${tabId}`);
  if (tabBtn) tabBtn.classList.add("active");
  if (tabSec) tabSec.classList.add("active");
  if (tabId === "map") setTimeout(() => map && map.invalidateSize(), 50);
  if (tabId === "charts") {
    ["chart-conductors", "chart-vmin", "chart-feeders"].forEach((id) => {
      const el = $(id);
      if (el && el.data) Plotly.Plots.resize(el);
    });
  }
}

function setupTabs() {
  document.querySelectorAll(".tab").forEach((t) => {
    t.addEventListener("click", () => activateTab(t.dataset.tab));
  });
  document.querySelectorAll("[data-jump-tab]").forEach((b) => {
    b.addEventListener("click", () => activateTab(b.dataset.jumpTab));
  });
}

// =========================================================================
// Controls
// =========================================================================
function setupControls() {
  const sync = (id, target, fmt) => {
    $(id).addEventListener("input", (e) => ($(target).textContent = fmt(e.target.value)));
  };
  sync("n_feeders", "nf-val", (v) => v);
  sync("CF", "cf-val", (v) => parseFloat(v).toFixed(2));
  sync("Vm_min", "vm-val", (v) => parseFloat(v).toFixed(2));
  $("run-btn").addEventListener("click", runPipeline);
}

// =========================================================================
// About modal
// =========================================================================
function setupModal() {
  const modal = $("about-modal");
  const openBtn = $("about-btn");
  const closeBtn = $("about-close");
  const backdrop = modal.querySelector(".modal-backdrop");
  const open = () => modal.removeAttribute("hidden");
  const close = () => modal.setAttribute("hidden", "");
  openBtn.addEventListener("click", open);
  closeBtn.addEventListener("click", close);
  backdrop.addEventListener("click", close);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") close();
  });
}

// =========================================================================
// Boot
// =========================================================================
document.addEventListener("DOMContentLoaded", async () => {
  initMap();
  setupTabs();
  setupControls();
  setupModal();
  await loadInputs();
});
