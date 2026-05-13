# GISEle Local — Detailed roadmap from v0.3 to v1.0

> This is the long-form, opinionated version of `ROADMAP.md`. Each milestone is
> scoped tightly enough to hand to Claude Code as a self-contained spec.
> The bullets in `ROADMAP.md` are the index; this doc is the substance.
> Last revised: 2026-05-12

## 0. Where we actually stand today

Shipped: v0.1 (FastAPI + Leaflet + Plotly app, Lacor sample, fixed-name file inputs, hardcoded UTM 36N) and v0.2 (auto-UTM detection, CRS validation, "Advanced" sidebar field, version badge).

The pipeline that actually works is: load `loads.gpkg` + `roads.shp` + `substation.gpkg` -> reproject -> road discretization -> Delaunay triangulation -> Steiner tree -> feeder clustering -> conductor sizing -> iterative load-flow until voltage converges -> render network on map + three Plotly charts + two tables. The whole loop runs in about 5-15 seconds on the Lacor data.

The locked-in constraints to be honest about: the user has to manually drop three correctly-named files in `data/`, the substation location is an input not a decision, demand is a single peak-load snapshot per building (no time series), there's no generation sizing (assumes grid-connected substation), and the only output number is total network length (no cost).

What works in the v0.1 deck that we must not break: the bundled Lacor flow. Anyone who clones the repo and runs `launch.bat` should still see the Lacor network render correctly at v1.0. This is non-negotiable.

## 1. The v1.0 vision in one paragraph

A web app where an investment officer or rural electrification planner draws a polygon on a map, hits "go", and 30-60 seconds later gets a designed distribution network with a substation location, hourly load profile per feeder, generation mix sizing if off-grid, total cost in USD, levelized cost of energy, and a PDF report ready to send to a financier. It distinguishes itself from Homer Pro (no network design), Vida (no engineering depth), and OnSSET (macro/country, not local) by being the only tool that does network + generation + cost at the village scale, openly, with productive use as a first-class input.

## 2. Architectural principles to keep us honest

**Don't break Lacor.** Every milestone preserves the default first-load experience. New features extend, never replace.

**Backend is FastAPI, frontend is vanilla JS + Leaflet + Plotly.** No React. No Streamlit. The old Streamlit version is reference only - its data-retrieval functions and UI patterns are valuable, its framework is not.

**State lives in the filesystem, not in memory.** Each "run" is a folder under `data/runs/<run_id>/`. The app can be killed and restarted without losing work. This also makes Hiba and Marco's review easier (they can inspect the inputs/outputs as files).

**Heavy methodology lives in `algorithms.py` and stays there.** New algorithms get new functions in that file. The orchestration in `main.py` wires them together. The UI in `app.py` + `static/` is a thin shell.

**Optional dependencies are gated.** Earth Engine, Renewables.ninja, WorldPop, and anything else needing credentials checks for env vars and returns `{status: "skipped", reason: "X_TOKEN not set"}` if missing. The app still runs without them.

**Decision-blocking discussions get parked, not chased.** If we hit an open architectural question (multi-substation, real-time collaboration, paid tier), we note it in this roadmap and keep shipping the next concrete milestone.

## 3. The milestones

### v0.3 - Area selection + essential OSM download (3 days)

**Goal:** Run the pipeline on any geography in the world by drawing a polygon on the map.

**You can do after, that you couldn't before:** Pick an area in Tanzania, Brazil, India, anywhere with OSM coverage, fetch buildings + roads automatically, run the same Lacor algorithm on it.

**Deliverables:**

Three new Python modules:
- `code/runs.py` - `create_run()`, `list_runs()`, `run_path(id)`. Creates `data/runs/<YYYYMMDD_HHMMSS_xxxxxx>/` with subdirs `inputs/{buildings,roads,power_lines,substations,poi,water}` and `outputs/`. Writes `meta.json` with run name + timestamp.
- `code/area_selection.py` - four functions for the four selection modes (polygon GeoJSON, point+radius, geocoded address, uploaded file), all writing `<run>/area.geojson` in EPSG:4326.
- `code/data_retrieve.py` - six OSM downloaders using `osmnx.features_from_polygon`: `fetch_buildings`, `fetch_roads`, `fetch_power_lines` (20 km buffer), `fetch_substations` (20 km buffer), `fetch_poi`, `fetch_water_bodies`. Each returns `{status, count, path}`. The 20-km buffer pattern comes from `old_GISEle-main/scripts/data_retrieve.py` and is correct: power lines and existing substations need regional context, buildings don't.

Three new FastAPI endpoints in `app.py`:
- `POST /api/area/select` - body specifies mode (`polygon`/`point`/`address`/`upload`) and the relevant payload, returns `{run_id, area_path}`.
- `POST /api/data/fetch` - body has `run_id` and list of datasets to download, returns per-dataset status.
- `GET /api/runs` - list runs for the (future) dropdown picker.

`main.py` change: `run_pipeline` accepts optional `run_id=None`. When set, reads inputs from `data/runs/<run_id>/inputs/` and writes to `data/runs/<run_id>/outputs/`. When `None`, falls back to current `data/` behavior (Lacor unchanged).

UI: a new sidebar section above the current pipeline params. Radio for area mode, "Fetch data" button, six dataset checkboxes (buildings + roads checked by default), per-dataset status icons. Pre-existing pipeline controls stay where they are.

For demand: flat kW. One number input in the sidebar (default 0.5 kW/building). Apply uniformly to every fetched building to build `loads.gpkg`.

For substation: auto-pin at the centroid of the largest building cluster (use DBSCAN with eps = 50 m, take largest cluster, take centroid, snap to nearest road). Show as a marker on the map.

**Out of scope (explicit):** Demand-by-tag, CSV demand upload, user-picked substation, Earth Engine, WorldPop, Renewables.ninja, elevation rasters, run history dropdown.

**Decisions needed before starting:**
- Do we save the bundled Lacor data into `data/runs/lacor_default/` to make it a "run" too, or keep it special-cased as the fallback when no run is active? Recommendation: keep it special. Lacor stays in `data/` as the bundled fallback. New runs go to `data/runs/`. Saves migration headache.
- OSM rate limiting: `osmnx` uses Overpass under the hood. Add a `User-Agent` string identifying GISEle Local and a 5-second retry on 429. If we hit limits in testing, switch to direct Overpass API calls with a configurable mirror.

**Validation:** Lacor still runs identically. Draw a polygon around Lacor, fetch buildings + roads, run pipeline - outputs match the bundled-data outputs within rounding. Geocode "Bovisa, Milano", fetch + run. Draw a polygon in the middle of the ocean, fetch buildings - empty result, helpful UI message, no crash.

**Release entry:** `v0.3.0 | Area selection (draw/address/coords/upload) + OSM fetch for buildings, roads, power lines, substations, POI, water. Per-run folders. Lacor flow unchanged.`

### v0.4 - Better demand modeling (3-4 days)

**Goal:** Stop pretending every building consumes 0.5 kW. Give the analyst real choices.

**You can do after:** Pick "residential = 0.3 kW, commercial = 1.0 kW, school = 2.0 kW, hospital = 5.0 kW" by OSM tag, or upload a CSV with one row per building.

**Deliverables:**

A new demand panel in the sidebar with three radio modes:
- **Flat kW** (same as v0.3, default).
- **By OSM tag**: shows a small editable table (tag -> kW) initialized from a bundled `data/defaults/demand_by_tag.json`. User can override per-row. Buildings without a matching tag fall back to the "residential" default with a UI warning.
- **CSV upload**: user uploads a CSV with `building_id, P_kW` columns. The backend joins on OSM ID. Buildings without a matching row use the residential default. Show coverage stat: "847 of 921 buildings matched (92%)".

Also add **MTF tier defaults**: a quick-select dropdown that pre-fills the flat-kW field. Tier 1 = 50 W, Tier 2 = 0.2 kW, Tier 3 = 0.8 kW, Tier 4 = 2.0 kW, Tier 5 = 8.0 kW. Source: ESMAP MTF framework, cite in the methodology tab.

Country-level demand defaults: a JSON file `data/defaults/demand_by_country.json` mapping country ISO codes to a sensible flat-kW value. Auto-populate based on which country the area falls in (use country boundaries from Natural Earth, bundled). User can still override.

**Out of scope:** Hourly profiles (v0.7), productive use overrides (v0.10).

**Decisions needed:**
- The OSM `building=*` tag is irregular. `building=yes` covers 60-70% of features in many places. Decision: treat untagged buildings as "residential" and surface the count, don't try to guess. The CSV upload mode is the escape hatch for analysts with better data.
- Should the demand-by-tag table be saved per run? Yes. Save into `<run>/inputs/demand_config.json` so re-runs are reproducible.

**Validation:** Re-run Lacor with flat 0.5 kW -> identical to v0.3. Re-run with MTF Tier 3 -> outputs scale predictably. Upload a CSV for Lacor with 50% buildings at 1 kW and 50% at 0.1 kW -> outputs reflect the mix.

**Release entry:** `v0.4.0 | Three demand modes (flat, by-tag, CSV). MTF tier presets. Country-level defaults.`

### v0.5 - Google Open Buildings + WorldPop (3-5 days)

**Goal:** Get buildings data better than OSM in places where OSM is thin (much of sub-Saharan rural Africa), and get population context for sanity-checking.

**You can do after:** Pick "use Open Buildings" in the data fetch panel; get 5-10x more building coverage in rural Tanzania than OSM gives you. See WorldPop population overlay alongside fetched buildings.

**Deliverables:**

Earth Engine integration in `code/data_retrieve.py`:
- `fetch_google_open_buildings(polygon, confidence_threshold=0.65, run_dir)` - uses Earth Engine's `GOOGLE/Research/open-buildings/v3/polygons` collection. Gated by `EE_SERVICE_ACCOUNT_JSON` env var pointing to a credentials file. Pattern from `old_GISEle-main/scripts/data_retrieve_scripts/buildings.py`.
- Merge logic: if both OSM and Open Buildings are fetched, dedupe by spatial join (keep OSM where it exists, supplement with Open Buildings for the rest). Tag each building with `source: osm | google_open_buildings`.

WorldPop in `code/data_retrieve.py`:
- `fetch_worldpop_population(area_geojson_path, year, run_dir)` - hits `https://api.worldpop.org/v1/services/stats?dataset=wpgpas&...`. Returns age-structure CSV + an optional raster. Pattern from old code.
- Pipeline doesn't consume WorldPop output, it's a context layer for the analyst.

Frontend:
- Add "Use Open Buildings" checkbox in the data fetch panel (only enabled if EE credentials are configured server-side).
- Add WorldPop checkbox to the data fetch list.
- Add a "Population density" layer toggle on the map (rendered as a translucent heatmap).
- Setup docs in `DEPLOY.md` for both: how to get an EE service account, how to set the env var.

**Out of scope:** Productive use, elevation rasters, satellite imagery, nighttime lights.

**Decisions needed:**
- Confidence threshold for Open Buildings. Google publishes confidence scores per polygon. Default 0.65 is conservative; 0.5 is aggressive. Start at 0.65, expose as advanced setting.
- Open Buildings has license terms requiring attribution. Add to "About" modal and the PDF report (v1.0).
- WorldPop sometimes times out for large areas. Add a 90-second timeout and a clear error message.

**Validation:** Run a small area in northern Tanzania with OSM only -> ~50 buildings. Same area with Open Buildings merged -> 800+ buildings. Pipeline runs and the network looks plausible (no isolated outliers, feeder lengths reasonable).

**Release entry:** `v0.5.0 | Google Open Buildings integration (Earth Engine, gated). WorldPop population fetch. OSM/Open Buildings dedup-merge.`

### v0.6 - Substation placement as decision variable (5-7 days)

**Goal:** Stop requiring the user to know where the substation should be. Let the tool decide, but let the user override.

**You can do after:** Hit "auto-place" and the algorithm picks a substation location optimized for minimum total cable length, snapped to a road. Click on the map to override.

**Deliverables:**

In `code/algorithms.py`:
- `place_substation(buildings_gdf, roads_gdf, mode="auto")` - modes:
  - `"auto"`: load-weighted centroid of buildings, snapped to nearest road within 500 m.
  - `"optimal"`: minimize sum of straight-line distances from each building to candidate substation locations, candidates = every road intersection. ~30 candidates in a typical village, brute force is fine.
  - `"user"`: take a (lat, lon) coordinate from the frontend.

UI:
- "Substation placement" sub-section in the sidebar with three radio modes.
- "Pick on map" button that arms a single-click handler on the map. Click sets a marker, posts to `POST /api/runs/<id>/substation`.
- Show the chosen location as a marker with a popup ("Auto-placed at load-weighted centroid" / "Optimized: min cable length" / "User-picked").

Save the substation location into `<run>/inputs/substation.gpkg` regardless of mode, so the pipeline reads it from one place.

**Out of scope:** Multiple substations (deferred to v0.11 maybe), HV-aware placement (needs PyPSA layer, not yet planned).

**Decisions needed:**
- "Optimal" is a brute-force search of road intersections. For very large areas (>10 sqkm) it could be slow. Cap at 50 candidates by sampling road intersections; warn if more than 50 exist.
- Talk to Corrado: he has a substation-placement genetic algorithm (mentioned in his May 2026 visit). If integrating it is <2 days, do it. If >2 days, defer to v0.11.

**Validation:** Lacor with "auto" mode -> substation appears near the building cluster center. Lacor with "optimal" -> similar location (small village, the centroid and the optimum are close). User-picked override works and reruns.

**Release entry:** `v0.6.0 | Substation placement: auto / optimal / user-picked. Pipeline reads substation.gpkg from run folder.`

### v0.7 - Hourly demand profiles (4-6 days)

**Goal:** Move from "peak-load-only" to "8760-hour profiles per building type". Foundation for off-grid sizing and energy-based conductor selection.

**You can do after:** See a load duration curve, see annual energy demand in MWh, the conductor sizing reflects average loading not just peak.

**Deliverables:**

Bundled profiles in `data/defaults/profiles/`:
- `residential_tier3.csv` - 8760-hour normalized profile (peaking at evening, trough overnight).
- `residential_tier4.csv`, `commercial.csv`, `school.csv`, `health_center.csv`, `productive_agro.csv`. Source: MTF documentation, IEA SDG7 dashboard, and a few that we'll synthesize from RISE survey data. Document each.

In `code/algorithms.py`:
- `build_load_profile(loads_gdf, profiles_dict, peak_kw_col="P_kW")` - multiply each building's normalized profile by its peak kW. Return an 8760 x n_buildings array.
- Modify `run_pipeline` to use the peak-of-aggregate-feeder-load (not sum of building peaks - those are diversified) for conductor sizing. Use `coincidence_factor` parameter (default 0.7, configurable).

UI:
- New "Profiles" sub-section under Demand. Maps building type to a profile. Defaults match the building-type table from v0.4.
- New chart on the Charts tab: "Load duration curve" - feeder current sorted descending, with rated current as a horizontal line.
- New chart: "Annual energy by feeder" (bar chart, MWh).
- New summary metric: "Total annual energy (MWh)", "Diversified peak (kW)".

**Out of scope:** Stochastic demand modeling, demand-side response.

**Decisions needed:**
- Coincidence factor default. Literature suggests 0.6-0.8 for residential clusters. Start at 0.7, expose as advanced.
- Profile granularity: hourly is fine for v0.7. 15-minute is overkill.
- Storage: 8760-hour data per building gets big. Store the profile templates once in `data/defaults/`, store only `(building_id, profile_name)` per run. Materialize the full matrix only at runtime.

**Validation:** Lacor with single residential profile -> load duration curve has the expected evening peak shape. Mixed profiles -> curve flattens, peak lower. Annual energy matches `peak_kW * 8760 * load_factor` within 5%.

**Release entry:** `v0.7.0 | Hourly demand profiles. Load duration curve. Diversified peak via coincidence factor. Annual energy in MWh.`

### v0.8 - Generation sizing (8-12 days)

**Goal:** Design off-grid and hybrid systems, not just grid-connected substations.

**You can do after:** Pick "off-grid PV + battery" or "hybrid PV + battery + diesel" or "grid-connected" (current default), get a sizing recommendation, see dispatch over a representative week.

**Deliverables:**

In `code/generation.py` (new file):
- `size_pv_battery(load_profile_8760, solar_profile_8760, target_reliability=0.95)` - returns `(pv_kW_peak, battery_kWh)`. Use linear programming via `pulp` or a simple sweep + dispatch simulator.
- `size_pv_battery_diesel(load, solar, max_diesel_kW)` - adds a diesel fallback.
- `dispatch_simulate(pv, battery, diesel, load)` - one-year rule-based dispatch. Returns hourly arrays of PV gen, battery SoC, diesel gen, unmet load.

Solar data:
- Default: synthetic typical-year profile based on latitude (fast, no API).
- Optional: PVGIS API (free, no token) for hourly real solar data. Gated, falls back to synthetic if unavailable.
- Optional: Renewables.ninja for higher fidelity. Gated by token.

UI:
- New "Generation" tab next to the existing tabs.
- Mode picker: Grid-connected / Off-grid (PV+battery) / Hybrid (PV+battery+diesel).
- Inputs: target reliability % (default 95%), max diesel size, capex inputs ($/kW for PV, $/kWh for battery, $/kW for diesel).
- Outputs: sized PV kW, battery kWh, diesel kW (if hybrid). Dispatch chart for one representative week. Unmet-load hours.

**Out of scope:** Panel-level layout, battery degradation modeling, complex dispatch optimization.

**Decisions needed:**
- Talk to Marina Petrelli (or her old code) - she did related work for the Michel project. Reuse vs reimplement.
- For pure off-grid, do we want the "substation" to still exist as a concept? Probably yes, as the central generation point. Reuse the substation location.

**Validation:** Lacor with grid-connected mode -> unchanged. Lacor with off-grid PV+battery -> sized PV around 200-400 kW, battery 800-1500 kWh. Hybrid -> smaller PV, smaller battery, diesel kicks in evenings.

**Release entry:** `v0.8.0 | Generation sizing: off-grid PV+battery and hybrid with diesel. Rule-based dispatch. Reliability metric.`

### v0.9 - Financial modeling (5-8 days)

**Goal:** Output a number a financier can chew on. Total cost, LCOE, payback at a given tariff.

**You can do after:** See total system capex broken down (cables, transformers, generation), LCOE in $/kWh, NPV at a discount rate, sensitivity sliders.

**Deliverables:**

Cost catalog in `data/defaults/cost_catalog.json`:
- Cables: $/km by conductor size (LV, MV).
- Transformers: $/kVA.
- Civil works for substation: lump sum range.
- Generation: $/kW for PV, $/kWh for Li-ion battery, $/kW for diesel, $/MWh for diesel fuel.
- Source: ESMAP cost tables, IRENA capacity-weighted averages. Cite.

In `code/financial.py`:
- `compute_capex(network_gdf, transformer_kva, generation_sizing, catalog)` - returns dict by category.
- `compute_lcoe(annual_energy_kwh, capex, opex_pct_capex_annual, discount_rate, lifetime_years)` - standard discounted-cash-flow formula.
- `compute_payback(lcoe, tariff_usd_per_kwh, annual_energy)` - when does NPV cross zero.

UI:
- New "Financial" tab.
- Inputs: discount rate (default 10%), O&M % of capex (default 3%), lifetime (default 20 years), tariff $/kWh (default 0.20).
- Outputs: capex breakdown waterfall chart, LCOE, payback, NPV, sensitivity table.
- Compare view: pick two saved runs, side-by-side cost breakdown.

**Out of scope:** Risk-adjusted WACC, subsidy modeling, currency conversion, escalation rates.

**Decisions needed:**
- Cost catalog versioning: a one-time import from ESMAP plus a Q1/Q3 refresh.
- Should LCOE include or exclude generation cost when off-grid? Yes, include. Document clearly.

**Validation:** Lacor with grid mode -> capex dominated by cables. Lacor off-grid -> capex dominated by PV + battery. LCOE for Lacor grid mode lands in $0.15-0.30/kWh range; off-grid $0.40-0.60/kWh.

**Release entry:** `v0.9.0 | Financial: capex breakdown, LCOE, NPV, tariff sensitivity. Cost catalog from ESMAP/IRENA.`

### v0.10 - Productive use overlays (7-12 days)

**Goal:** This is the differentiator no competing tool gets right. Make productive use a first-class input, not an afterthought.

**You can do after:** Overlay agricultural crops, water bodies for irrigation, industrial parcels. Translate those overlays into additional electrical load. Scenario-plan ("activate 30% of irrigation potential").

**Deliverables:**

Data integration:
- ESA WorldCover (10 m global land cover): crops, water, urban, etc.
- OpenStreetMap industrial polygons (`landuse=industrial`).
- ESA cropland intensity if available.

In `code/productive_use.py`:
- `derive_productive_load(area_geojson, activation_scenario)` - returns additional kW load polygons. Categories: irrigation (W/ha by crop type), agro-processing (per-mill kW), cold storage (per-facility kW), industrial (per-parcel area-based).
- Activation scenarios: "current activity" (low), "moderate intensification" (medium), "full potential" (high).

UI:
- New "Productive use" tab.
- Toggle layers on map: crops (colored by type), water bodies, industrial.
- Scenario slider: 0% -> 100% activation.
- Aggregate metric: "Productive-use share of total demand" (donut chart by category).
- Re-run pipeline with productive load included.

**Out of scope:** Detailed crop-energy intensity (just three categories: high/medium/low). Income / poverty modeling.

**Decisions needed:**
- Licensing of ESA WorldCover for redistribution (it's open, with attribution).
- Geographic coverage: Africa first, then global.
- Calibration: get a single Tanzanian or Ugandan dataset with ground truth productive load, calibrate the W/ha factors. Otherwise numbers are vibes.

**Validation:** Lacor area with productive use -> load increases proportionally to surrounding cropland. Compare to v0.9 LCOE: if productive use doubles annual energy, LCOE should drop somewhat.

**Release entry:** `v0.10.0 | Productive use overlays: crops, water, industrial. Scenario activation slider. Load contribution by category.`

### v1.0 - Production launch (5-10 days + comms work)

**Goal:** Make it real. Public deployment, professional URL, signup, PDF report export, paper.

**Deliverables:**
- Custom domain with SSL. Probably `gisele.world` or similar. Render or Fly.io with reserved resources, not free tier.
- User accounts (optional, only if rate-limiting becomes a problem). Simple email + token, no passwords.
- Save / load run state - already implemented via run folders, just needs a "share this run" URL.
- PDF report export: 5-page summary with maps, charts, key numbers.
- A short paper / technical note: "GISEle Local: open-source village electrification design". Authors: Darlain + Hiba + Corrado + Marco + maybe Alek.
- "About" page with proper attribution to OSM, Google Open Buildings, WorldPop, ESA, ESMAP, RISE, Renewables.ninja.
- Tutorial: a 10-minute screencast walking through Lacor -> custom area -> off-grid sizing -> financial report.

**Out of scope:** Mobile-native app, real-time collaboration, white-labeling.

**Decisions needed:**
- Sustaining team after PhD + IFC commitments.
- Marketing: ESMAP, World Bank energy practice, off-grid LinkedIn community, the OnSSET mailing list.
- License remains MIT. Earth Engine integration requires per-user EE auth at v1.0.

**Release entry:** `v1.0.0 | Production launch. gisele.world domain. PDF reports. Methodology paper. Sustained.`

## 4. Cross-cutting concerns

### Data licensing summary

- OSM: ODbL, free for any use, must attribute.
- Google Open Buildings: CC BY 4.0, free with attribution. Earth Engine T&Cs apply.
- WorldPop: CC BY 4.0.
- ESA WorldCover: CC BY 4.0.
- Renewables.ninja: free for non-commercial, attribution. Commercial use of GISEle Local at v1.0 may need a paid plan or a workaround.
- PVGIS: free, attribution requested.
- Natural Earth: public domain.
- ESMAP cost tables: public, attribute.

Attribution should appear in the "About" modal, the PDF report, and any paper/blog post.

### Testing strategy

v0.3-v0.5: manual testing on Lacor + 2-3 new areas (Bovisa for urban Italy, Pernambuco for Brazil, somewhere in Tanzania).

v0.6+: introduce pytest in `code/tests/`. Snapshot tests for the pipeline outputs on the Lacor data - if any change shifts Lacor's total-network-length by more than 1%, the test fails and forces a documented reason.

### Deployment

v0.3-v0.6: keep Replit for free dev hosting + local launch.bat for serious work.

v0.7+: move to Render or Fly.io with a reserved 1 GB RAM tier.

v1.0: custom domain, SSL, monitoring (Sentry for errors), basic uptime alerts.

### What we'll never build

- A scenario optimization layer ("find the cheapest design across N variations").
- Real-time multi-user collaboration.
- A mobile app.
- White-label / OEM customization.
- HV transmission design. That's PyPSA's job. GISEle Local stops at the substation primary terminal.

## 5. Open architectural questions to nail before v0.5

1. **Run identity.** Internal ID for the filesystem (timestamp + random suffix), user-supplied name in the meta. Already supported by the v0.3 spec.

2. **Open Buildings vs OSM precedence.** OSM where present (it's edited by humans), Open Buildings to fill the gaps. Tag each. Let the user see and override.

3. **Coincidence factor philosophy.** Global default with a "per-type override" advanced option. Start global.

4. **Generation tab vs integrated.** Separate tab. The user can choose "design network only" or "design network + generation".

5. **Methodology paper authorship.** Lock now. Recommendation: Darlain (lead), Hiba (co-author for backend methodology), Corrado (co-author for substation placement + urbanity), Marco (co-author for context). Alek if he contributes.

## 6. Suggested order of operations

**Weeks 1-2 (May-June 2026):** v0.3. Single biggest unblock.

**Week 3:** Demo v0.3 to Hiba and Corrado. v0.4 / v0.5 priorities may shift.

**Weeks 4-5:** v0.4 (demand modes) and v0.5 (Open Buildings + WorldPop) can be done in parallel.

**Weeks 6-7:** v0.6 (substation placement) - talk to Corrado first.

**Weeks 8-10:** v0.7 (hourly profiles). Foundation for v0.8.

**Weeks 11-13:** v0.8 (generation sizing). Biggest individual milestone.

**Weeks 14-15:** v0.9 (financial).

**Weeks 16-19:** v0.10 (productive use). The differentiator. Take time.

**Weeks 20-22:** v1.0 launch.

Total: roughly 5-6 months of part-time work.
