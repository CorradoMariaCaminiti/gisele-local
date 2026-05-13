# GISEle Local — Master Roadmap & AI Brief

Single source of truth for the two-AI workflow:
- **Sonnet (the brain)** reads this and plans. It picks the next milestone, surfaces decisions, and writes specs for Claude Code.
- **Claude Code in VS Code (the arm)** reads the specs and executes. It edits files, runs the server, and reports back.

Both should re-read Section 1 ("Where we are right now") at the start of every session.

---

## 0. Brief for Sonnet (the AI thinking partner)

### Your role

You are Darlain's strategic thinking partner for GISEle Local. You are not the implementer.

When Darlain has a coding task, you write a **Claude Code spec** (Section 4) that he pastes into Claude Code in VS Code. Your spec is the only thing Claude Code sees — make it self-contained, scoped, and explicit about what NOT to touch.

### Standing rules

1. **Re-read this file at session start.** Especially Section 1.
2. **Lacor stays working.** Every milestone preserves the bundled-Lacor default experience. New features extend, never replace.
3. **FITS paper before GISEle Local** in the PhD priority order. Workstream 1 has a Week 7 deadline. Flag conflicts.
4. **Anchor on the gap.** GISEle Local fills the space between Homer Pro (commercial, no network), Vida (graphics, no depth), and OnSSET (macro, not local). Every feature should reinforce that wedge.
5. **The IFC test.** Before adding a feature, ask: would an IFC investment officer say "this changes my financing decision"? If yes, keep going. If no, defer.
6. **Cut, don't sprawl.** When in doubt about a milestone scope, cut features and ship sooner. The Angola-thread mistake was writing an 8-day v0.3 spec when 3 days was enough.
7. **Use absolute dates** when saving memory. "Next Tuesday" → 2026-05-19.
8. **Don't fabricate state.** If you don't know what's currently in the code or memory, ask Darlain to check, or tell him to ask Claude Code to read the file.

### Communication style

- Darlain opens with half-formed ideas. Sharpen them into questions before answering.
- He thinks fast and switches topics fast. Track the thread.
- One recommendation, not three ranked options.
- Avoid hedging ("perhaps", "you might want to consider"). Be direct.
- Match his pace. Skip preamble.

### Memory writes

When the conversation produces a real decision (scope, timing, ownership), write it to auto-memory. Examples:
- "Decided to ship v0.4 by 2026-06-15." → project memory.
- "Replit chosen over Render for v1.0 deploy because domain already wired." → feedback memory.
- "Hiba owns the demand-modeling backend for v0.4." → project memory.

---

## 1. Where we are right now (2026-05-12)

### Shipped

| Version | Date | What |
|---|---|---|
| v0.1.0 | 2026-05-12 | Initial release. FastAPI + Leaflet + Plotly. Lacor sample. |
| v0.1.1 | 2026-05-12 | Standardized file names (`data/loads.gpkg` etc.). De-Lacor-ified UI. |
| v0.2.0 | 2026-05-12 | Auto-detect UTM zone. Optional `target_crs` parameter. "Advanced" sidebar field. CRS validation. `crs_used` in result summary. |
| v0.3.0 | 2026-05-12 | In-browser area selection. Overpass fetch (5 km² cap). OSM buildings → loads (flat kW). Draggable substation. Run folder isolation. Reset to sample. Overpass mirror fallback chain. |
| v0.4a | 2026-05-12 | MTF tier selector (T1–T5). Full UI redesign: Inter, numbered sidebar, border-only cards. "Load Lacor test area" link. Substation drag fix. |
| v0.4b | 2026-05-12 | OSM tag → 5-class building classification (residential/commercial/industrial/hospital/school). Per-class MTF demand tiers. Color-coded markers. Click-to-override popup. Manual add road/building. Password protection. GeoJSON/GPKG polygon upload. Full UI redesign: dark brand strip, tab nav (Area/Run/Results), resizable panel. Polygon size check (5 km²). Layer toggles fixed. Lacor reset clears state. |

### In flight: v0.4c (AI building classification)

Gemini Vision + Mapbox satellite tiles for untagged buildings. Design spec ready. Awaiting Corrado call before scoping.

### Standing locks (won't change without explicit decision)

- No CSV upload for custom demand (Mode C) — deferred, not requested yet.
- Substation location is input or auto-centroid; no algorithmic optimization yet (v0.5).
- Single-area at a time. No run history or dropdown of past runs.
- Single peak-load snapshot. No time series (v0.6).
- No generation sizing (assumes grid-connected substation) (v0.7).
- No financial output (v0.8).

### Environment

- Python 3.13.13 in `gisele_env/` at repo root.
- Key versions: geopandas 1.0.1, fastapi 0.136.1, pyproj 3.7.2, requests 2.34.0, pandapower.
- Launcher: `code/launch.bat` (uses absolute path to `gisele_env\Scripts\python.exe`, has `pause` so errors are visible).
- Server: `python code/app.py` from repo root, binds `0.0.0.0:$PORT` (default 8000).
- Replit deploy config: `.replit` + `replit.nix` at root (untested end-to-end yet).

### Reference codebase (do NOT copy verbatim)

The old Streamlit version lives at:
`C:\Users\darla\OneDrive\__Future\0c_PHD\6_2026 Reframing\1_modelling\Local GISEle\old_GISEle-main\GISEle-main\`

It has useful patterns for OSM/WorldPop/Renewables.ninja data fetching that we'll borrow in later milestones. The Streamlit framework itself is dead. Read for ideas, write fresh code.

---

## 2. Current state (v0.4b shipped, 2026-05-12)

v0.4b shipped and repo cleaned for GitHub. The app is fully functional end-to-end: draw polygon → fetch OSM → classify buildings → set per-class MTF tiers → run network design → results in browser.

### Next: v0.4c — AI building classification

For buildings OSM can't tag (most of Sub-Saharan Africa), use Gemini Flash + Mapbox satellite tiles to classify visually. Architecture spec is ready (see Section 3). Before speccing Claude Code, have the Corrado call to confirm whether to also integrate Google Open Buildings as a building footprint source.

**Deferred:** CSV upload for custom demand (Mode C) — not requested by any user yet, low priority.

---

## 2b. Archive — v0.3 finish spec (shipped)

This is the next Claude Code spec to send.

### Goal

End v0.3 with three things verified working: (a) a successful Overpass fetch on a known-good polygon, (b) the rendered loads + roads on the map, (c) the pipeline running on fetched data and producing results.

### Spec for Claude Code

```
Claude Code spec: v0.3 — finish + validate

Repo root: C:\Users\darla\OneDrive\__Future\0c_PHD\6_2026 Reframing\1_modelling\Local GISEle\Hiba Master Theisis\gisele-local\
Files to touch: code/app.py, code/static/app.js
Files NOT to touch: code/main.py, code/algorithms.py, data/, code/static/index.html, code/static/style.css

Three fixes:

1. code/static/app.js — add a guard at the top of fetchArea():

   async function fetchArea() {
     if (!drawnPolygon) {
       setFetchStatus("Draw a polygon first.", "error");
       return;
     }
     // ... rest unchanged ...
   }

2. code/app.py — improve the 404 error messages in /api/fetch-area.
   Replace the two HTTPException(status_code=404, ...) lines with these
   more helpful versions that tell the user what to try next:

   if not building_points:
       raise HTTPException(
           status_code=404,
           detail=(
               f"No buildings found in this {round(area_sqm/1e6, 3)} km² polygon. "
               f"This usually means the area is in a region with sparse OSM coverage, "
               f"or the polygon is too small. Try a larger polygon (1-3 km²) "
               f"over a clearly populated area."
           ),
       )
   if not road_lines:
       raise HTTPException(
           status_code=404,
           detail=(
               f"No roads found in this polygon. OSM may not have road data "
               f"for this area. Try a polygon that includes a visible road network."
           ),
       )

3. code/app.py — add an info log line right after the Overpass response parses, so
   we can see the counts in the server console even when the request fails. Add
   immediately after `osm_data = resp.json()` and before the parsing loop:

   n_elements = len(osm_data.get("elements", []))
   print(f"Overpass returned {n_elements} elements for {round(area_sqm/1e6, 3)} km² polygon")

Validation:
1. Restart the server (launch.bat).
2. Hard-refresh browser.
3. Click "Fetch OSM data" without drawing — should now show "Draw a polygon first." in red.
4. Draw a polygon ~500 m square centered on the Lacor settlement (around lat 2.78, lon 32.30).
   The bundled sample data is right there, so OSM should have buildings.
5. Click Fetch. Watch the server console — it should print the Overpass element count.
6. Expected: blue dots (buildings) and grey lines (roads) appear, red star substation, status
   shows "Fetched: N buildings, M road segments (X.XXX km²). Ready to run."
7. Click "Run pipeline". Confirm it runs against the fetched data and produces a network.
8. Click "Back to sample data" — confirm Lacor reloads cleanly.

After shipping (Sonnet should append to Section 7 below):
| v0.3.1 | 2026-MM-DD | v0.3 hardening: empty-polygon guard, clearer 404 messages, Overpass count logging. End-to-end validated. |

Do not change algorithms.py. Do not change main.py. Do not modify the data folder.
```

When that succeeds, v0.3 is **done** and you can move to v0.4.

---

## 3. Roadmap v0.4 → v1.0

Cut tighter than the Angola-thread version. Each milestone is independently shippable. No multi-week saga.

### v0.4 — Better demand modeling (3-5 days)

**Goal:** Stop forcing 0.3 kW for every building. Three modes, picked by radio.

**Deliverables:**
- Mode A: flat kW (current default).
- Mode B: by OSM tag. Bundled `data/defaults/demand_by_tag.json` maps `residential=0.3`, `commercial=1.0`, `school=2.0`, `hospital=5.0`, `yes=0.3` (fallback). Editable table in sidebar. Untagged buildings → residential default with UI warning.
- Mode C: CSV upload. User provides `building_id, P_kW`. Backend joins by OSM way ID. Show coverage: "847/921 buildings matched (92%)".
- MTF tier preset dropdown (Tier 1=50 W, 2=200 W, 3=800 W, 4=2 kW, 5=8 kW) that pre-fills the flat-kW field.

**Out of scope:** hourly profiles (v0.6), per-country defaults (defer).

**Open questions:** which OSM tag namespace to trust (`building=*` is irregular). Default: trust `amenity=*` for non-residential, fall back to `building=*`. Untagged → residential.

**Effort:** 3-5 days.

**Spec template note for Sonnet:** new file `data/defaults/demand_by_tag.json`. Modify `code/app.py` to accept `demand_mode` in `FetchAreaParams` and `RunParams`. Touch `code/main.py` only in the demand-assignment step. Frontend: new "Demand" sub-section in sidebar above the Run button.

### v0.5 — Substation placement (3-5 days)

**Goal:** Let the algorithm pick a substation, not just the user.

**Deliverables:**
- Three modes in sidebar: Auto / Optimal / User-picked.
  - **Auto** (current default): load-weighted centroid, snap to nearest road within 500 m.
  - **Optimal**: brute-force minimize total straight-line distance from each building. Candidate set = road intersections. Cap at 50 candidates.
  - **User-picked**: click on map (already works).
- Show placement reason in popup ("Auto: building centroid" / "Optimal: min cable length").

**Out of scope:** Multiple substations. HV-aware placement.

**Open question (ask Corrado):** he has a genetic-algorithm substation placement from the Uganda study. If wrapping it takes <2 days, use it. If >2 days, ship the brute-force version and revisit later.

**Effort:** 3-5 days (or +3 if Corrado's GA gets integrated).

### v0.6 — Hourly demand profiles (4-6 days)

**Goal:** Move from peak-only to 8760-hour profiles. Foundation for v0.7 generation sizing.

**Deliverables:**
- Bundled profiles in `data/defaults/profiles/`: residential tier 2/3/4, commercial, school, hospital, productive_agro. Source: MTF + IEA SDG7.
- Build per-building load matrix in `main.py` (don't materialize 8760×n_buildings on disk; build at runtime).
- Use diversified peak (peak of aggregated feeder load, not sum of building peaks) for conductor sizing. New parameter: `coincidence_factor` (default 0.7).
- New chart: load duration curve per feeder.
- New summary metric: `total_annual_energy_MWh`, `diversified_peak_kW`.

**Out of scope:** stochastic demand, demand-side response.

**Effort:** 4-6 days.

### v0.7 — Generation sizing (5-8 days)

**Goal:** Design off-grid and hybrid systems.

**Deliverables:**
- Mode picker: Grid-connected (current) / Off-grid PV+battery / Hybrid PV+battery+diesel.
- `code/generation.py`: `size_pv_battery(load_8760, solar_8760, target_reliability)`, `size_pv_battery_diesel(...)`, `dispatch_simulate(...)`.
- Solar default: synthetic latitude-based typical year (fast, no API). Optional: PVGIS API (free, no token).
- New "Generation" tab: sized PV kW, battery kWh, diesel kW, dispatch chart for representative week, unmet-load hours.

**Out of scope:** Panel-level layout, battery degradation, complex dispatch optimization.

**Open question (ask Marina, if reachable):** any reusable code from her old Michel project?

**Effort:** 5-8 days.

### v0.8 — Financial modeling (4-6 days)

**Goal:** Output a cost number and an LCOE.

**Deliverables:**
- `data/defaults/cost_catalog.json`: cables ($/km by size), transformers ($/kVA), generation ($/kW PV, $/kWh battery, $/kW diesel, $/MWh fuel). Source: ESMAP/IRENA.
- `code/financial.py`: `compute_capex`, `compute_lcoe`, `compute_payback`.
- New "Financial" tab: capex waterfall, LCOE, NPV, tariff sensitivity slider.

**Out of scope:** Risk-adjusted WACC, subsidies, currency conversion.

**Effort:** 4-6 days.

### v0.9 — Productive use overlays (5-10 days) — THE DIFFERENTIATOR

**Goal:** This is the feature nobody else does. Don't ship v1.0 without it.

**Deliverables:**
- Integrate ESA WorldCover (10 m land cover) and OSM `landuse=industrial`.
- `code/productive_use.py`: derive additional load from crops (irrigation kW/ha), water (pumping), industrial (kW/parcel).
- Three intensity scenarios: current / moderate / full activation. Slider in UI.
- New "Productive use" tab with map overlays + donut chart of demand by category.

**Out of scope:** Detailed crop-specific energy intensity (just 3-4 categories). Income/poverty modeling.

**Open question:** calibration. Get one ground-truth dataset (Lacor or another well-studied area) to anchor the W/ha numbers. Without that, results are vibes.

**Effort:** 5-10 days.

### v1.0 — Production launch (3-5 days + comms)

**Goal:** Make it real. Custom domain. PDF reports. Paper.

**Deliverables:**
- Replit deploy with reserved VM on Hostinger custom domain (subdomain TBD).
- PDF report export (maps + charts + key numbers, 5 pages).
- "Share this run" URL (run folder already supports it).
- Short technical note describing methodology. Authors: Darlain + Hiba + Corrado + Marco + Alek.
- Attribution page covering OSM, ESA, ESMAP, IRENA, etc.

**Out of scope:** Mobile app, real-time collaboration, white-labeling.

**Effort:** 3-5 days dev + non-trivial comms work.

---

## 4. Claude Code spec template

Every spec Sonnet writes for Claude Code should have these sections in this order. No exceptions.

```
Claude Code spec: <version + one-line goal>

Repo root: <absolute Windows path>
Files to touch: <comma-separated whitelist>
Files NOT to touch: <comma-separated denylist, e.g. algorithms.py, data/>

[Optional] Architecture overview: <2-3 lines explaining the design before the code>

Per-file changes:
  1. <file path>
     - <change 1 with exact code snippet>
     - <change 2 with exact code snippet>
     ...

  2. <next file>
     ...

Validation:
  1. <concrete step, e.g. "Run python code/app.py">
  2. <expected outcome>
  3. ...

After shipping (append to Section 7 of ROADMAP.md):
  | v0.X.Y | 2026-MM-DD | <one-line description> |
```

### Anti-patterns Sonnet should avoid

- **No "do whatever you think is best"** language. Claude Code interprets vagueness as license to refactor.
- **No moving files** without explicit reason. The file structure is stable.
- **No installing new packages** without listing them in the spec. (For v0.3 we forgot `requests` — Claude Code had to debug, install, retry.)
- **No claiming the code does X** if you didn't read the relevant lines. Tell Claude Code to read first.
- **No specs over ~150 lines.** If the spec is longer, the milestone is too big and should be split.

### Patterns Sonnet should keep

- **Always specify NOT to touch** `algorithms.py`. It's the methodology's stable core.
- **Always include a Validation block** with at least one concrete `python ...` command and the expected output.
- **Always specify the release log entry** as a copy-pasteable table row.
- **For frontend changes, mention browser hard-refresh** as a validation step (Claude Code keeps forgetting, the user wastes 10 minutes wondering why nothing changed).

---

## 5. Open architectural decisions

Park these until they become blocking. Don't decide alone — Marco, Corrado, or Hiba should weigh in.

| # | Decision | When it becomes blocking | Default if undecided |
|---|---|---|---|
| 1 | OSM precedence vs Open Buildings | v0.5 (when adding Open Buildings) | OSM wins where present, OB fills gaps |
| 2 | Coincidence factor: global or per-load-type? | v0.6 | Global, default 0.7, expose as advanced |
| 3 | Multi-substation support | If a user requests it | Single substation, error if data implies more |
| 4 | User accounts / auth | If rate-limiting becomes a problem | None, IP-based rate limit only |
| 5 | Sustaining team after PhD + IFC | v1.0 launch | Open issue, document in paper |
| 6 | Paper authorship | v1.0 | Darlain (lead) + Hiba + Corrado + Marco + Alek |
| 7 | Costs catalog refresh cadence | After v0.8 | Manual annual refresh from ESMAP |
| 8 | Productive use calibration data | v0.9 | Lacor-area dataset (if Hiba can produce it) |

---

## 6. Memory references

Sonnet should read these at session start (silently). If a file is missing, ask Darlain before fabricating context.

| Path | What's in it |
|---|---|
| Auto-memory `MEMORY.md` | Index of decisions, feedback, project memories |
| `project_gisele_plans_2026q2.md` | The May 12 2026 Corrado call. Vision. Stakeholder roles. |
| `project_fits_*.md` | FITS paper status. Higher PhD priority than GISEle Local. |
| `mba_ucl_offer.md` | MBA offer context. Affects time budget decisions. |
| `reference_gisele_local_roadmap.md` | Pointer to this file. |

Reference codebases:
- Current: `C:\Users\darla\OneDrive\__Future\0c_PHD\6_2026 Reframing\1_modelling\Local GISEle\Hiba Master Theisis\gisele-local\`
- Old Streamlit version (patterns only): `C:\Users\darla\OneDrive\__Future\0c_PHD\6_2026 Reframing\1_modelling\Local GISEle\old_GISEle-main\GISEle-main\` — useful for OSM/WorldPop/Renewables.ninja data fetching idioms.

---

## 7. Release log

| Version | Date | Highlights |
|---|---|---|
| v0.1.0 | 2026-05-12 | Initial release. FastAPI + Leaflet + Plotly. Lacor sample dataset, working pipeline. |
| v0.1.1 | 2026-05-12 | Standardized file names (`data/loads.gpkg`, `data/roads.shp`, etc.). De-Lacor-ified UI text. `run_pipeline(data_dir, ...)` signature. |
| v0.2.0 | 2026-05-12 | Auto-detect UTM zone from data centroid. Optional `target_crs` parameter. "Advanced" CRS field in sidebar. CRS validation on inputs. `crs_used` in result summary. `launch.bat` calls venv python directly with `pause` for errors. |
| v0.3.0 | 2026-05-12 | In-browser area selection via Leaflet.draw. `/api/fetch-area` with Overpass API (5 km² cap). Buildings → loads with flat kW/building (Mode A). Auto-centroid substation with draggable override. Run folder isolation in `data/runs/<run_id>/`. `/api/reset` to return to sample data. Overpass mirror (kumi.systems), bbox query, rate limit scoped to /api/run only. End-to-end validated. |
| v0.4a | 2026-05-12 | MTF tier selector (T1–T5 kW presets, custom field). Full UI redesign: Inter font, numbered sidebar sections (1·Area / 2·Parameters / 3·Results), border-only cards, pulsing run status, 2-col summary grid. "Load Lacor test area" shortcut. Substation drag fix (rewrites substation.gpkg before run). |
| v0.4b-ui | 2026-05-12 | Full UI redesign: dark navy brand strip, tabs (Area/Run/Results), clean white panels. File upload for polygon study area (.geojson/.gpkg). Layer toggles (Roads, Loads, Feeders, etc.) wired to named layer groups. Lacor reset clears all frontend + backend state. Auto-switch to Results tab after run. Metric cards show cable length, Vmin, feeders, transformer, CRS. Per-class tier grid built dynamically in JS. Overpass multi-mirror fallback (6 mirrors, 30s timeout each). |

---

## How the two-AI workflow runs

For Darlain (you), in practice:

1. **Open a new conversation with Sonnet** in the Work & Research project. Paste:
   > Read `ROADMAP.md` in the gisele-local repo. That's your brief.

2. **Tell Sonnet what you want to work on today.** Example: "Finish v0.3" or "Plan v0.4 demand modeling."

3. **Sonnet writes a Claude Code spec** following the Section 4 template. It pastes the spec into the chat.

4. **You copy the spec, paste it into Claude Code in VS Code.** Claude Code executes.

5. **When Claude Code finishes, you tell Sonnet** how it went. Sonnet updates the release log in Section 7 and parks any new decisions in Section 5.

6. **Repeat** for the next milestone.

When in doubt, Sonnet should err on the side of asking one clarifying question rather than writing a 200-line spec on an uncertain premise.
