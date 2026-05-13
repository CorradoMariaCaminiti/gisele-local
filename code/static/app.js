// =========================================================================
// GISEle Local — frontend v0.4b
// =========================================================================

const CLASS_COLORS = {
  residential: "#4a90e2",
  commercial:  "#f5a623",
  industrial:  "#9b59b6",
  hospital:    "#e74c3c",
  school:      "#2ecc71",
};

const CLASS_LABELS = ["residential", "commercial", "industrial", "hospital", "school"];

const CLASS_DISPLAY = {
  residential: "Residential",
  commercial:  "Commercial",
  industrial:  "Industrial",
  hospital:    "Hospital",
  school:      "School",
};

// Per-class MTF peak kW — mirrors backend MTF_TIERS["peak_kw"]
const MTF_PEAK_KW = {
  "T1": { residential: 0.003, commercial: 0.100, industrial: 0.200, hospital: 0.100, school: 0.050, unknown: 0.003 },
  "T2": { residential: 0.050, commercial: 0.500, industrial: 1.000, hospital: 1.000, school: 0.500, unknown: 0.050 },
  "T3": { residential: 0.200, commercial: 2.000, industrial: 5.000, hospital: 5.000, school: 2.000, unknown: 0.200 },
  "T4": { residential: 0.800, commercial: 8.000, industrial: 20.00, hospital: 15.00, school: 5.000, unknown: 0.800 },
  "T5": { residential: 2.000, commercial: 20.00, industrial: 50.00, hospital: 30.00, school: 10.00, unknown: 2.000 },
};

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

// =========================================================================
// State
// =========================================================================
let map, osmTile, satTile;
let drawControl = null;
let drawnPolygon = null;
let fetchedSubstation = null;
let addingBuilding = false;
let addingRoad = false;

// Named layer refs — used by layer toggles
let roadsLayer      = null;
let loadsLayer      = null;
let substationLayer = null;
let steinerLayer    = null;
let feedersLayer    = null;
let buildingsLayer  = null;
let studyAreaLayer  = null;

const classOverrides  = {};
const buildingMarkers = {};
const markerData      = {};
const classTiers = {
  residential: "T2",
  commercial:  "T2",
  industrial:  "T2",
  hospital:    "T2",
  school:      "T2",
};

const $ = (id) => document.getElementById(id);

function getAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  const pw = ($("password-input") || {}).value || "";
  if (pw) headers["Authorization"] = `Bearer ${pw}`;
  return headers;
}

// =========================================================================
// Status helper
// =========================================================================
function setStatus(el, msg, type) {
  if (!msg) { el.style.display = "none"; return; }
  el.className = "status-bar " + (type || "info");
  el.textContent = msg;
  el.style.display = "";
}

// =========================================================================
// Tab navigation
// =========================================================================
function setupTabs() {
  document.querySelectorAll(".tab").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    });
  });
}

function switchTab(tabName) {
  const btn = document.querySelector(`.tab[data-tab="${tabName}"]`);
  if (btn) btn.click();
}

// =========================================================================
// Map
// =========================================================================
function initMap() {
  map = L.map("map").setView([2.78, 32.30], 15);

  osmTile = L.tileLayer(
    "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 19, attribution: "© OpenStreetMap" }
  ).addTo(map);

  satTile = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "© Esri" }
  );

  // Tile radio toggle
  document.querySelectorAll('input[name="tile"]').forEach(radio => {
    radio.addEventListener("change", () => {
      if (radio.value === "osm") { map.addLayer(osmTile); map.removeLayer(satTile); }
      else                       { map.addLayer(satTile); map.removeLayer(osmTile); }
    });
  });

  // Leaflet.draw setup — add control to map permanently
  const drawnItems = new L.FeatureGroup();
  map.addLayer(drawnItems);

  drawControl = new L.Control.Draw({
    draw: {
      polygon: { shapeOptions: { color: "#2563eb", fillOpacity: 0.15 } },
      polyline: false, rectangle: false, circle: false,
      circlemarker: false, marker: false,
    },
    edit: { featureGroup: drawnItems, remove: true },
  });
  map.addControl(drawControl);

  map.on(L.Draw.Event.CREATED, (e) => {
    if (e.layerType === "polygon") {
      drawnItems.clearLayers();
      drawnItems.addLayer(e.layer);
      const geom = e.layer.toGeoJSON().geometry;
      // Client-side area check (~5 km² in degrees² ≈ 0.00045 at equator; use bounds as proxy)
      const bounds = e.layer.getBounds();
      const latDiff = bounds.getNorth() - bounds.getSouth();
      const lonDiff = bounds.getEast()  - bounds.getWest();
      const approxKm2 = latDiff * 111 * lonDiff * 111 * Math.cos(bounds.getCenter().lat * Math.PI / 180);
      if (approxKm2 > 5.5) {
        drawnItems.clearLayers();
        setStatus($("fetch-status"), `Polygon too large (~${approxKm2.toFixed(1)} km²). Maximum is 5 km². Zoom in and redraw.`, "err");
        return;
      }
      drawnPolygon = geom;
      $("fetch-btn").disabled = false;
      setStatus($("fetch-status"), `Polygon drawn (~${approxKm2.toFixed(2)} km²). Click 'Fetch OSM data' to continue.`, "info");
    } else if (e.layerType === "polyline" && addingRoad) {
      addingRoad = false;
      $("add-road-hint").textContent = "";
      handleRoadDrawn(e.layer);
    }
  });
}

// =========================================================================
// Layer toggles
// =========================================================================
function setupLayerToggles() {
  const layerMap = {
    "lyr-roads":      () => roadsLayer,
    "lyr-loads":      () => loadsLayer,
    "lyr-substation": () => substationLayer,
    "lyr-steiner":    () => steinerLayer,
    "lyr-feeders":    () => feedersLayer,
    "lyr-buildings":  () => buildingsLayer,
    "lyr-study_area": () => studyAreaLayer,
  };
  Object.entries(layerMap).forEach(([id, getLayer]) => {
    const cb = $(id);
    if (!cb) return;
    cb.addEventListener("change", () => {
      const layer = getLayer();
      if (!layer) return;
      if (cb.checked) map.addLayer(layer);
      else map.removeLayer(layer);
    });
  });
}

function syncLayerCheckboxes() {
  const pairs = [
    ["lyr-roads",      roadsLayer],
    ["lyr-loads",      loadsLayer],
    ["lyr-substation", substationLayer],
    ["lyr-steiner",    steinerLayer],
    ["lyr-feeders",    feedersLayer],
    ["lyr-buildings",  buildingsLayer],
    ["lyr-study_area", studyAreaLayer],
  ];
  pairs.forEach(([id, layer]) => {
    const cb = $(id);
    if (cb) cb.checked = layer ? map.hasLayer(layer) : false;
  });
}

// =========================================================================
// Class-tier grid (injected into #class-tier-grid)
// =========================================================================
function buildTierGrid() {
  const grid = $("class-tier-grid");
  grid.innerHTML = CLASS_LABELS.map(cls => {
    const color = CLASS_COLORS[cls];
    const pills = ["T1","T2","T3","T4","T5"].map(t =>
      `<button class="tier-pill${classTiers[cls] === t ? " active" : ""}" data-tier="${t}">${t}</button>`
    ).join("");
    return `<div class="class-tier-row" data-class="${cls}">
      <span class="class-tier-label">
        <span class="class-dot" style="background:${color}"></span>
        ${CLASS_DISPLAY[cls]}
      </span>
      <div class="tier-pills">${pills}</div>
    </div>`;
  }).join("");

  grid.querySelectorAll(".class-tier-row").forEach(row => {
    const cls = row.dataset.class;
    row.querySelectorAll(".tier-pill").forEach(pill => {
      pill.addEventListener("click", () => {
        row.querySelectorAll(".tier-pill").forEach(p => p.classList.remove("active"));
        pill.classList.add("active");
        classTiers[cls] = pill.dataset.tier;
      });
    });
  });
}

// =========================================================================
// Sample data (inputs)
// =========================================================================
async function loadInputs() {
  try {
    const res = await fetch("/api/inputs");
    const data = await res.json();

    if (studyAreaLayer) { map.removeLayer(studyAreaLayer); studyAreaLayer = null; }
    if (buildingsLayer) { map.removeLayer(buildingsLayer); buildingsLayer = null; }
    if (roadsLayer)     { map.removeLayer(roadsLayer);     roadsLayer     = null; }
    if (loadsLayer)     { map.removeLayer(loadsLayer);     loadsLayer     = null; }
    if (substationLayer){ map.removeLayer(substationLayer); substationLayer = null; }

    const sa = data.study_area && data.study_area.geojson;
    if (sa && sa.features) {
      studyAreaLayer = L.geoJSON(sa, {
        style: { color: "#9ca3af", weight: 1, fill: false, dashArray: "5,4" },
      });
    }

    const bg = data.buildings && data.buildings.geojson;
    if (bg && bg.features) {
      buildingsLayer = L.geoJSON(bg, {
        style: { color: "#d4a574", weight: 0.5, fillColor: "#fef3c7", fillOpacity: 0.45 },
      });
    }

    const rd = data.roads && data.roads.geojson;
    if (rd && rd.features) {
      roadsLayer = L.geoJSON(rd, { style: { color: "#6b7280", weight: 2 } }).addTo(map);
    }

    const ld = data.loads && data.loads.geojson;
    if (ld && ld.features) {
      loadsLayer = L.geoJSON(ld, {
        pointToLayer: (f, latlng) => {
          const p = f.properties["P [kW]"] || 0;
          return L.circleMarker(latlng, {
            radius: Math.max(3, Math.sqrt(p) * 1.5),
            color: "#1e40af", fillColor: "#3b82f6", fillOpacity: 0.65, weight: 1,
          });
        },
        onEachFeature: (f, layer) => {
          const p = f.properties;
          layer.bindPopup(`<b>Load</b><br>P: ${(p["P [kW]"] || 0).toFixed(2)} kW`);
        },
      }).addTo(map);
      const b = loadsLayer.getBounds();
      if (b.isValid()) map.fitBounds(b, { padding: [40, 40] });
    }

    const ss = data.substation && data.substation.geojson;
    if (ss && ss.features) {
      substationLayer = L.geoJSON(ss, {
        pointToLayer: (f, latlng) => L.marker(latlng, { icon: substationIcon() })
          .bindPopup("<b>Substation</b>"),
      }).addTo(map);
    }

    syncLayerCheckboxes();
  } catch (e) {
    console.warn("loadInputs failed:", e.message);
  }
}

function substationIcon() {
  return L.divIcon({
    html: '<svg width="28" height="28" viewBox="0 0 28 28"><polygon points="14,2 17,11 26,11 19,17 22,26 14,20 6,26 9,17 2,11 11,11" fill="#ef4444" stroke="#7f1d1d" stroke-width="1"/></svg>',
    className: "", iconSize: [28, 28], iconAnchor: [14, 14],
  });
}

// =========================================================================
// Clear layers
// =========================================================================
function clearFetchedLayers() {
  [loadsLayer, roadsLayer].forEach(l => {
    if (l && map.hasLayer(l)) map.removeLayer(l);
  });
  loadsLayer = null;
  roadsLayer = null;
}

function clearResultLayers() {
  [steinerLayer, feedersLayer].forEach(l => {
    if (l && map.hasLayer(l)) map.removeLayer(l);
  });
  steinerLayer = null;
  feedersLayer = null;
}

// =========================================================================
// Fetch area
// =========================================================================
async function fetchArea() {
  if (!drawnPolygon) return;
  const btn = $("fetch-btn");
  btn.disabled = true;
  btn.textContent = "Fetching…";
  setStatus($("fetch-status"), "Querying Overpass for buildings and roads…", "running");

  const body = {
    polygon: drawnPolygon,
    tiers: { ...classTiers },
    substation_lon: null,
    substation_lat: null,
  };

  try {
    const res = await fetch("/api/fetch-area", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      let errMsg;
      if (typeof data.detail === "string") {
        errMsg = data.detail;
      } else if (Array.isArray(data.detail)) {
        errMsg = `HTTP ${res.status} — ` + data.detail.map(e => `${(e.loc||[]).slice(-1)[0]}: ${e.msg}`).join("; ");
      } else {
        errMsg = `HTTP ${res.status}`;
      }
      setStatus($("fetch-status"), "Error: " + errMsg, "err");
      return;
    }

    // Clear old overrides and markers
    Object.keys(classOverrides).forEach(k => delete classOverrides[k]);
    Object.keys(buildingMarkers).forEach(k => delete buildingMarkers[k]);
    Object.keys(markerData).forEach(k => delete markerData[k]);

    clearFetchedLayers();

    // Loads layer — color-coded by building class
    if (data.loads_geojson) {
      const group = L.featureGroup();
      let idx = 0;
      data.loads_geojson.features.forEach((f) => {
        const mk = String(idx++);
        const bclass = f.properties.building_class || "residential";
        const osm_way_id = f.properties.osm_way_id;
        const kw = f.properties["P [kW]"] || 0;
        const color = CLASS_COLORS[bclass] || CLASS_COLORS.residential;
        const [lon, lat] = f.geometry.coordinates;
        const marker = L.circleMarker([lat, lon], {
          radius: 5, color, fillColor: color, fillOpacity: 0.85, weight: 1.5,
        });
        marker.bindPopup(() => buildPopupHtml(mk));
        group.addLayer(marker);
        buildingMarkers[mk] = marker;
        markerData[mk] = {
          bclass, kw, osm_way_id,
          original_class: f.properties.original_class || bclass,
        };
      });
      loadsLayer = group.addTo(map);
    }

    if (data.roads_geojson) {
      roadsLayer = L.geoJSON(data.roads_geojson, {
        style: { color: "#6b7280", weight: 2 },
      }).addTo(map);
    }

    // Substation marker
    if (substationLayer) { map.removeLayer(substationLayer); substationLayer = null; }
    fetchedSubstation = data.substation;
    substationLayer = L.marker([data.substation.lat, data.substation.lon], {
      draggable: true, icon: substationIcon(),
    }).bindPopup("<b>Substation</b><br>Drag to reposition.").addTo(map);
    substationLayer.on("dragend", (e) => {
      const ll = e.target.getLatLng();
      fetchedSubstation = { lon: ll.lng, lat: ll.lat };
    });

    if (loadsLayer) map.fitBounds(loadsLayer.getBounds(), { padding: [40, 40] });

    $("class-legend").style.display = "block";
    $("manual-tools").style.display = "block";

    const assumedCount = data.assumed_residential_count || 0;
    if (assumedCount > 0) {
      $("assumed-res-note").style.display = "block";
    } else {
      $("assumed-res-note").style.display = "none";
    }

    const assumedNote = assumedCount > 0
      ? ` (${assumedCount} unidentified → assumed residential)` : "";
    setStatus($("fetch-status"),
      `Fetched: ${data.n_buildings} buildings${assumedNote}, ${data.n_road_segments} road segments (${data.area_km2} km²). Ready to run.`,
      "ok"
    );
    $("run-btn").disabled = false;
    $("run-btn").title = "";
    syncLayerCheckboxes();
  } catch (e) {
    setStatus($("fetch-status"), "Request failed: " + e.message, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = "Fetch OSM data";
  }
}

// =========================================================================
// Popup builder
// =========================================================================
function buildPopupHtml(mk) {
  const d = markerData[mk] || {};
  const currentClass = classOverrides[mk] || d.bclass || "residential";
  const tierKey = classTiers[currentClass] || "T2";
  const kw = (MTF_PEAK_KW[tierKey] || {})[currentClass] ?? d.kw ?? 0;
  const isAssumed = d.original_class === "unknown";
  const options = CLASS_LABELS.map(
    c => `<option value="${c}"${c === currentClass ? " selected" : ""}>${CLASS_DISPLAY[c]}</option>`
  ).join("");
  return `
    <div style="min-width:180px">
      <b style="text-transform:capitalize">${CLASS_DISPLAY[currentClass] || currentClass}</b>
      <span style="float:right;color:#6b7280;font-size:0.85em">${kw.toFixed(3)} kW (${tierKey})</span><br>
      ${isAssumed ? `<span style="font-size:0.75em;color:#d97706">⚠ Unidentified — assumed residential</span><br>` : ""}
      ${d.osm_way_id ? `<span style="font-size:0.75em;color:#9ca3af">OSM ${d.osm_way_id}</span><br>` : ""}
      <label style="font-size:0.82em;margin-top:5px;display:block">
        Override class:
        <select style="width:100%;margin-top:3px;font-size:0.9em"
          onchange="window.applyClassOverride('${mk}', this.value)">
          ${options}
        </select>
      </label>
    </div>`;
}

window.applyClassOverride = function(mk, newClass) {
  if (!newClass) return;
  classOverrides[mk] = newClass;
  if (markerData[mk]) markerData[mk].bclass = newClass;
  const marker = buildingMarkers[mk];
  if (!marker) return;
  const color = CLASS_COLORS[newClass] || CLASS_COLORS.residential;
  marker.setStyle({ color, fillColor: color, fillOpacity: 0.85, weight: 1.5 });
  marker.redraw();
  marker.setPopupContent(buildPopupHtml(mk));
};

// =========================================================================
// Run pipeline
// =========================================================================
async function runPipeline() {
  const btn = $("run-btn");
  btn.disabled = true;
  btn.textContent = "Running…";
  setStatus($("run-status"), "Routing the network and sizing conductors (1–3 min)…", "running");

  const crsRaw = ($("target_crs")?.value || "").trim();
  const params = {
    n_feeders: parseInt($("n_feeders").value, 10),
    CF: parseFloat($("CF").value),
    Vm_min: parseFloat($("Vm_min").value),
    target_crs: crsRaw === "" ? null : crsRaw,
    substation_lon: fetchedSubstation ? fetchedSubstation.lon : null,
    substation_lat: fetchedSubstation ? fetchedSubstation.lat : null,
    tiers: { ...classTiers },
    class_overrides: (() => {
      const out = {};
      Object.entries(classOverrides).forEach(([mk, cls]) => {
        const wayId = (markerData[mk] || {}).osm_way_id;
        if (wayId != null && wayId !== "") out[String(wayId)] = cls;
      });
      return out;
    })(),
  };

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(params),
    });
    if (res.ok) {
      const r2 = await fetch("/api/results");
      const full = await r2.json();
      clearResultLayers();
      renderResultLayers(full.layers || {});
      renderSummary(full.summary || {});
      renderCharts(full.summary || {}, full.layers || {});
      $("log-pre").textContent = full.log || "(no log)";
      $("results-empty").style.display = "none";
      $("results-content").style.display = "block";
      setStatus($("run-status"), "Run complete. Results in Results tab.", "ok");
      syncLayerCheckboxes();
      switchTab("results");
    } else {
      let data = {};
      try { data = await res.json(); } catch (_) {}
      $("log-pre").textContent = data.log || "(no log captured)";
      $("results-empty").style.display = "none";
      $("results-content").style.display = "block";
      setStatus($("run-status"), "Error: " + (data.error || data.detail || `HTTP ${res.status}`), "err");
      switchTab("results");
    }
  } catch (e) {
    setStatus($("run-status"), "Request failed: " + e.message, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = "Run pipeline";
  }
}

// =========================================================================
// Result layers
// =========================================================================
function renderResultLayers(layers) {
  if (layers.steiner && layers.steiner.features) {
    steinerLayer = L.geoJSON(layers.steiner, {
      style: { color: "#1e3a8a", weight: 1.5, dashArray: "3,4", opacity: 0.55 },
    });
  }

  if (layers.feeders && layers.feeders.features) {
    feedersLayer = L.geoJSON(layers.feeders, {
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
    // Sync feeders checkbox (default checked, now has layer)
    const cb = $("lyr-feeders");
    if (cb) cb.checked = true;
  }
}

// =========================================================================
// Summary metrics
// =========================================================================
function renderSummary(summary) {
  const grid = $("summary-grid");
  const metrics = [
    { key: "total_length_km", label: "Cable length", unit: "km", wide: true },
    { key: "Vmin_actual",     label: "Vmin (pu)", unit: "" },
    { key: "n_feeders_used",  label: "Feeders", unit: "" },
    { key: "trafo_kva",       label: "Transformer", unit: "kVA" },
    { key: "crs_used",        label: "CRS", unit: "", wide: true },
  ];

  // Derive missing keys from what the backend actually returns
  const s = { ...summary };
  if (s.total_length_m != null && s.total_length_km == null)
    s.total_length_km = s.total_length_m / 1000;
  if (s.Vmin != null && s.Vmin_actual == null)
    s.Vmin_actual = s.Vmin;
  if (s.trafo_size_kVA != null && s.trafo_kva == null)
    s.trafo_kva = s.trafo_size_kVA;
  if (s.n_feeders != null && s.n_feeders_used == null)
    s.n_feeders_used = s.n_feeders;

  grid.innerHTML = metrics.map(m => {
    const v = s[m.key] ?? "—";
    const disp = (typeof v === "number")
      ? (Number.isInteger(v) ? v : v.toFixed(3))
      : v;
    const unitHtml = m.unit
      ? ` <small style="font-size:13px;font-weight:400;color:var(--text-3)">${m.unit}</small>`
      : "";
    return `<div class="metric${m.wide ? " wide" : ""}">
      <div class="metric-value">${disp}${unitHtml}</div>
      <div class="metric-label">${m.label}</div>
    </div>`;
  }).join("");
}

// =========================================================================
// Charts
// =========================================================================
function renderCharts(summary, layers) {
  const ca = $("charts-area");
  ca.innerHTML =
    `<div id="chart-conductors" style="height:180px"></div>
     <div id="chart-vmin" style="height:160px;margin-top:8px"></div>
     <div id="chart-feeders" style="height:160px;margin-top:8px"></div>`;

  if (typeof Plotly === "undefined") return;

  const plotCfg = { responsive: true, displaylogo: false };
  const margin  = { t: 20, l: 60, r: 20, b: 50 };

  // Conductor distribution
  const cd = summary.conductor_distribution || {};
  const condNames = Object.keys(cd);
  const condLenKm = condNames.map(k => (cd[k] || 0) / 1000);
  Plotly.newPlot("chart-conductors",
    [{ x: condNames, y: condLenKm, type: "bar",
       marker: { color: ["#fbbf24","#fb923c","#f87171","#dc2626"] },
       text: condLenKm.map(x => x.toFixed(2)), textposition: "auto" }],
    { yaxis: { title: "Length [km]" }, margin },
    plotCfg
  );

  // Voltage convergence
  const vp = summary.v_min_progression || [];
  Plotly.newPlot("chart-vmin",
    [{ x: vp.map((_, i) => i + 1), y: vp, type: "scatter", mode: "lines+markers",
       line: { color: "#2563eb", width: 2 }, marker: { size: 8 } }],
    {
      xaxis: { title: "Iteration" }, yaxis: { title: "Vmin [pu]" },
      shapes: [{ type: "line", x0: 1, x1: Math.max(vp.length, 1),
                 y0: 0.95, y1: 0.95, line: { color: "#dc2626", dash: "dash", width: 2 } }],
      margin,
    },
    plotCfg
  );

  // Per-feeder length
  if (layers.feeders && layers.feeders.features) {
    const byFeeder = {};
    layers.feeders.features.forEach(f => {
      const fid = f.properties.Feeder ?? -1;
      byFeeder[fid] = (byFeeder[fid] || 0) + (f.properties.length || 0);
    });
    const feederIds = Object.keys(byFeeder).sort((a,b) => Number(a)-Number(b));
    const feederLensKm = feederIds.map(k => byFeeder[k] / 1000);
    Plotly.newPlot("chart-feeders",
      [{ x: feederLensKm, y: feederIds.map(k => "Feeder " + k),
         type: "bar", orientation: "h",
         marker: { color: feederIds.map(k => FEEDER_PALETTE[Number(k) % FEEDER_PALETTE.length]) },
         text: feederLensKm.map(x => x.toFixed(2)), textposition: "auto" }],
      { xaxis: { title: "Length [km]" }, margin: { t: 20, l: 100, r: 20, b: 50 } },
      plotCfg
    );
  }
}

// =========================================================================
// Manual feature addition
// =========================================================================
function setManualStatus(msg, type) {
  setStatus($("manual-status"), msg, type);
}

function placeBuildingOnClick(e) {
  if (!addingBuilding) return;
  addingBuilding = false;
  map.getContainer().style.cursor = "";
  $("add-building-controls").style.display = "none";
  submitManualBuilding(e.latlng);
}

async function submitManualBuilding(latlng) {
  const bclass = $("add-bclass").value;
  const tier   = $("add-btier").value;
  setManualStatus("Adding building…", "running");
  try {
    const res = await fetch("/api/add-features", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        buildings: [{ lon: latlng.lng, lat: latlng.lat, building_class: bclass, tier }],
        roads: [],
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setManualStatus("Error: " + (data.detail || `HTTP ${res.status}`), "err");
      return;
    }
    const color = CLASS_COLORS[bclass] || CLASS_COLORS.residential;
    const mk = `manual_${Date.now()}`;
    const marker = L.circleMarker([latlng.lat, latlng.lng], {
      radius: 5, color, fillColor: color, fillOpacity: 0.85, weight: 1.5,
    });
    marker.bindPopup(() => buildPopupHtml(mk));
    if (loadsLayer) loadsLayer.addLayer(marker);
    else marker.addTo(map);
    buildingMarkers[mk] = marker;
    markerData[mk] = { bclass, kw: 0, osm_way_id: null, original_class: bclass };
    setManualStatus(`Building added — ${CLASS_DISPLAY[bclass]}, ${tier}.`, "ok");
  } catch (e) {
    setManualStatus("Request failed: " + e.message, "err");
  }
}

async function handleRoadDrawn(layer) {
  const geom = layer.toGeoJSON().geometry;
  setManualStatus("Adding road…", "running");
  try {
    const res = await fetch("/api/add-features", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ buildings: [], roads: [geom] }),
    });
    const data = await res.json();
    if (!res.ok) {
      setManualStatus("Error: " + (data.detail || `HTTP ${res.status}`), "err");
      return;
    }
    const roadViz = L.geoJSON({ type: "Feature", geometry: geom }, {
      style: { color: "#6b7280", weight: 2.5 },
    });
    if (roadsLayer) roadsLayer.addLayer(roadViz);
    else roadViz.addTo(map);
    setManualStatus(`Road segment added (${data.added_roads} saved).`, "ok");
  } catch (e) {
    setManualStatus("Request failed: " + e.message, "err");
  }
}

// =========================================================================
// File upload
// =========================================================================
function setupFileUpload() {
  $("upload-area-input").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    setStatus($("fetch-status"), "Uploading polygon…", "running");
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await fetch("/api/upload-area", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) {
        setStatus($("fetch-status"), "Upload failed: " + (data.detail || ""), "err");
        return;
      }
      drawnPolygon = data.polygon;
      $("fetch-btn").disabled = false;
      setStatus($("fetch-status"), `Polygon loaded: ${data.feature_count} vertices. Click Fetch OSM data.`, "ok");
    } catch (err) {
      setStatus($("fetch-status"), "Upload failed: " + err.message, "err");
    }
    // Reset input so same file can be re-uploaded if needed
    e.target.value = "";
  });
}

// =========================================================================
// Controls wiring
// =========================================================================
function setupControls() {
  // Slider display sync
  $("n_feeders").addEventListener("input", e => {
    $("n_feeders_val").textContent = e.target.value;
  });
  $("CF").addEventListener("input",       e => $("CF_val").textContent = parseFloat(e.target.value).toFixed(2));
  $("Vm_min").addEventListener("input",   e => $("Vm_min_val").textContent = parseFloat(e.target.value).toFixed(2));

  // Draw polygon
  $("draw-poly-btn").addEventListener("click", () => {
    new L.Draw.Polygon(map).enable();
  });

  // Fetch
  $("fetch-btn").addEventListener("click", fetchArea);

  // Run
  $("run-btn").addEventListener("click", runPipeline);

  // Lacor test
  $("lacor-test-btn").addEventListener("click", async (e) => {
    e.preventDefault();
    // Reset backend
    await fetch("/api/reset", { method: "POST", headers: getAuthHeaders() });
    // Clear frontend state
    clearFetchedLayers();
    clearResultLayers();
    if (substationLayer) { map.removeLayer(substationLayer); substationLayer = null; }
    Object.keys(classOverrides).forEach(k => delete classOverrides[k]);
    Object.keys(buildingMarkers).forEach(k => delete buildingMarkers[k]);
    Object.keys(markerData).forEach(k => delete markerData[k]);
    drawnPolygon = null;
    fetchedSubstation = null;
    $("class-legend").style.display = "none";
    $("manual-tools").style.display = "none";
    $("results-empty").style.display = "block";
    $("results-content").style.display = "none";
    // Set Lacor bbox
    drawnPolygon = {
      type: "Polygon",
      coordinates: [[
        [32.277, 2.755], [32.310, 2.755],
        [32.310, 2.795], [32.277, 2.795],
        [32.277, 2.755],
      ]],
    };
    $("fetch-btn").disabled = false;
    map.fitBounds([[2.755, 32.277], [2.795, 32.310]], { padding: [20, 20] });
    setStatus($("fetch-status"), "Lacor area loaded. Click 'Fetch OSM data' to continue.", "info");
    syncLayerCheckboxes();
  });

  // Add road
  $("add-road-btn").addEventListener("click", () => {
    addingRoad = true;
    $("add-road-hint").textContent = "Click to trace the road. Double-click to finish.";
    $("add-building-controls").style.display = "none";
    setManualStatus("", "");
    new L.Draw.Polyline(map, { shapeOptions: { color: "#6b7280", weight: 2.5 } }).enable();
  });

  // Add building
  $("add-building-btn").addEventListener("click", () => {
    addingBuilding = true;
    $("add-building-controls").style.display = "block";
    $("add-road-hint").textContent = "Click anywhere on the map to place the building.";
    setManualStatus("", "");
    map.getContainer().style.cursor = "crosshair";
    map.once("click", placeBuildingOnClick);
  });

  // Cancel building
  $("cancel-add-building-btn").addEventListener("click", () => {
    addingBuilding = false;
    map.off("click", placeBuildingOnClick);
    map.getContainer().style.cursor = "";
    $("add-building-controls").style.display = "none";
    $("add-road-hint").textContent = "";
  });

  // Reset to sample data
  $("reset-btn").addEventListener("click", async (e) => {
    e.preventDefault();
    await fetch("/api/reset", { method: "POST", headers: getAuthHeaders() });
    clearFetchedLayers();
    clearResultLayers();
    if (substationLayer) { map.removeLayer(substationLayer); substationLayer = null; }
    drawnPolygon = null;
    fetchedSubstation = null;
    $("fetch-btn").disabled = true;
    $("class-legend").style.display = "none";
    $("manual-tools").style.display = "none";
    $("results-empty").style.display = "block";
    $("results-content").style.display = "none";
    setStatus($("fetch-status"), "", "");
    setStatus($("run-status"), "", "");
    Object.keys(classOverrides).forEach(k => delete classOverrides[k]);
    Object.keys(buildingMarkers).forEach(k => delete buildingMarkers[k]);
    Object.keys(markerData).forEach(k => delete markerData[k]);
    await loadInputs();
  });
}

// =========================================================================
// Panel resize
// =========================================================================
function setupPanelResize() {
  const handle = $("panel-resize-handle");
  const panel  = document.querySelector(".panel");
  if (!handle || !panel) return;

  let dragging = false;
  let startX   = 0;
  let startW   = 0;

  handle.addEventListener("mousedown", (e) => {
    dragging = true;
    startX   = e.clientX;
    startW   = panel.getBoundingClientRect().width;
    handle.classList.add("dragging");
    document.body.style.cursor    = "col-resize";
    document.body.style.userSelect = "none";
    e.preventDefault();
  });

  document.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    const newW = Math.max(220, Math.min(560, startW + (e.clientX - startX)));
    panel.style.width    = newW + "px";
    panel.style.minWidth = newW + "px";
    map && map.invalidateSize();
  });

  document.addEventListener("mouseup", () => {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove("dragging");
    document.body.style.cursor     = "";
    document.body.style.userSelect = "";
    map && map.invalidateSize();
  });
}

// =========================================================================
// Boot
// =========================================================================
document.addEventListener("DOMContentLoaded", async () => {
  initMap();
  setupTabs();
  buildTierGrid();
  setupLayerToggles();
  setupControls();
  setupFileUpload();
  setupPanelResize();

  // Show password field if server requires it
  try {
    const cfg = await (await fetch("/api/config")).json();
    if (cfg.password_required) $("password-block").style.display = "block";
  } catch (_) {}

  await loadInputs();
});
