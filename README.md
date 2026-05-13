# ⚡ GISEle Local

**Open-source low-voltage electricity network design.** Draw a polygon anywhere in the world, fetch buildings and roads from OpenStreetMap, classify them by type and demand tier, then run a full LV network design — Steiner routing, conductor sizing, breaker selection, converged load flow — straight in your browser. No GIS software, no installs beyond Python.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900.svg?logo=leaflet&logoColor=white)](https://leafletjs.com/)

> **Status:** v0.4b. The sample dataset shipped in `data/` is the Lacor hospital area, northern Uganda (St. Mary's Hospital Lacor). Draw your own polygon to design any area with OSM coverage.

![GISEle Local screenshot](reference/Images/Solution_5_feeders_1.jpeg)
_Sample output: five LV feeders on the Lacor settlement. Feeder color = cluster ID, line thickness = conductor cross-section._

---

## What this does

GISEle Local takes the geographic and electrical inputs of a settlement and produces a complete LV network design in a few minutes:

1. **Area definition.** Draw a polygon on the map (up to 5 km²), upload a GeoJSON/GPKG boundary, or load the bundled Lacor sample.
2. **OSM data fetch.** Queries OpenStreetMap for all buildings and roads inside your polygon. Buildings become demand points; roads become preferred cable corridors.
3. **Building classification.** Each building is classified from its OSM tags: residential, commercial, industrial, hospital, or school. Untagged buildings default to residential. Click any marker to override. Per-class demand is set by MTF tier (T1–T5) independently for each class.
4. **Manual corrections.** Add missing roads (draw polyline) or buildings (click to place) directly on the map — useful when OSM coverage is sparse.
5. **Network design.** Routes feeders along roads using a Steiner tree on a weighted graph (roads discounted, off-road expensive). Picks conductor cross-sections from a NAYY catalog. Sizes breakers. Runs a pandapower load flow and iterates until voltage converges or the algorithm gives up and tells you the area needs more feeders.

The result: colored feeder lines on the map, summary metrics (cable length, Vmin, transformer size, CRS), and a log you can read if something goes wrong.

## Why this exists

There's a gap in the rural electrification tools market:

- **Homer Pro** is commercial and good at energy balance, but has no network design.
- **Vida** has slick visualizations and almost no technical depth.
- **OnSSET** is great at country-scale planning, useless at neighborhood scale.
- **The original GISEle** (Politecnico di Milano research code) is powerful but lives in a Python script that takes a PhD to operate.

GISEle Local is the practical neighborhood-scale tool the field needs: open source, web-accessible, technically sound, opinionated about defaults so a non-expert can produce a credible design.

## Quick start (local)

You need Python 3.11+ and a few hundred MB of free disk space.

```bash
# 1. Clone
git clone https://github.com/darlainedeme/gisele-local.git
cd gisele-local

# 2. Create a virtual environment and install dependencies
python -m venv gisele_env

# Windows
gisele_env\Scripts\activate
# Mac/Linux
source gisele_env/bin/activate

pip install -r requirements.txt

# 3. Launch (from the code/ directory)
cd code
python app.py
```

A browser tab opens at `http://localhost:8000`. On Windows you can also double-click `code/launch.bat`.

**First steps:**
- The app loads with the Lacor sample data already on the map.
- Switch to the **Run** tab and click **Run pipeline** to design the sample network.
- Or go to the **Area** tab, draw a polygon over any populated area, click **Fetch OSM data**, then run.

### Password protection (optional)

If you're hosting the app and want to prevent others from burning your Overpass quota, set a password in the environment before launching:

```bash
# Windows
set GISELE_PASSWORD=your_secret_here
python app.py

# Mac/Linux
GISELE_PASSWORD=your_secret_here python app.py
```

A password field appears in the sidebar. All fetch and run requests require it. Copy `.env.example` to `.env` and fill in the values if you also plan to use the AI classification feature (v0.4c, coming soon).

## Try it online (Replit)

The same app is hosted on Replit so you don't need to install anything:

- **Live URL:** _coming soon_
- **Cold start:** ~30 seconds if it's been idle
- **Run time:** 2–5 minutes per click (Replit shared CPU is slower than your laptop)
- **Rate limit:** 5 pipeline runs per IP per hour (fetch calls are unlimited)

## Repository layout

```
gisele-local/
├── README.md
├── LICENSE
├── requirements.txt
├── .env.example          ← copy to .env and fill in API keys / password
├── .gitignore
├── .replit               ← Replit deployment config
├── replit.nix            ← Replit system deps (gdal, geos, proj)
│
├── code/                 ← all source code
│   ├── app.py            ← FastAPI server + all API endpoints
│   ├── main.py           ← LV routing pipeline orchestration
│   ├── algorithms.py     ← graph partitioning helpers (Steiner, feeder bisection)
│   ├── launch.bat        ← Windows one-click launcher
│   ├── static/           ← frontend (index.html, style.css, app.js, logo.png)
│   └── outputs/          ← pipeline outputs (gitignored, regenerated each run)
│
├── data/                 ← Lacor sample dataset (swap files to design another area)
│   ├── loads.gpkg              demand points, column: P [kW]
│   ├── substation.gpkg         LV root node (MV/LV transformer secondary)
│   ├── roads.shp + siblings    road network (cable corridors)
│   ├── buildings.shp + sibs    building footprints (visual context only)
│   └── study_area.shp + sibs   spatial boundary
│   └── runs/                   ← user-fetched OSM runs (gitignored)
│
├── reference/            ← background material (not used by code)
│   ├── Lacor_year_data_V4_clean.xlsx
│   ├── linesTypes.xlsx
│   ├── lv_network_documentation.docx
│   ├── Presentations/
│   └── Images/
│
└── docs/                 ← GitHub Pages landing
    └── index.html
```

## MTF demand tiers

Building demand is set using the [Multi-Tier Framework](https://www.esmap.org/se4all-multitier-framework-measuring-energy-access/) from ESMAP/SE4All. Each building class has independent tier selection:

| Tier | Residential | Commercial | Industrial | Hospital | School |
|------|-------------|------------|------------|----------|--------|
| T1   | 3 W         | 50 W       | 100 W      | 500 W    | 100 W  |
| T2   | 50 W        | 500 W      | 1 kW       | 1 kW     | 500 W  |
| T3   | 200 W       | 2 kW       | 5 kW       | 5 kW     | 2 kW   |
| T4   | 800 W       | 5 kW       | 15 kW      | 15 kW    | 5 kW   |
| T5   | 2 kW        | 10 kW      | 50 kW      | 30 kW    | 10 kW  |

All MTF dimensions (peak kW, energy kWh/day, hours/day, reliability) are stored per building in `loads.gpkg` for future use.

## Network design methodology

Adapted from the GISEle methodology (Politecnico di Milano, Corigliano et al. 2020).

| Stage | What happens |
|-------|--------------|
| Load + reproject | Read inputs, auto-detect UTM zone from data centroid |
| Discretize roads | Split road network into 30 m segments |
| Intersection nodes | Add nodes at road crossings (planar graph) |
| Delaunay triangulation | Connect loads, road nodes, and substation; weight roads cheap |
| Steiner tree | Min-weight spanning tree connecting all loads to substation |
| Momentum computation | Each node carries `load × distance to root` |
| Feeder clustering | Recursive momentum-balanced bisection into N feeders |
| Per-feeder subtrees | Rebuild Steiner tree per cluster |
| Cable sizing | Pandapower load flow; pick conductors (NAYY 50/70/120/150 mm²) and breakers |
| Iterative convergence | Upgrade worst-bus conductor until Vmin ≥ threshold |

## Roadmap

| Version | Status | What |
|---------|--------|------|
| v0.4c | Next | AI building classification via Gemini Vision (satellite tile fetch + inference for untagged buildings) |
| v0.5 | Planned | Substation placement as a decision variable (brute-force or GA) |
| v0.6 | Planned | Hourly demand profiles + diversified peak |
| v0.7 | Planned | Off-grid / hybrid generation sizing (PV + battery + diesel) |
| v0.8 | Planned | Cost modeling (CAPEX, LCOE, tariff sensitivity) |
| v0.9 | Planned | Productive-use overlays (crops, water, industry via ESA WorldCover) |
| v1.0 | Planned | PDF report export, shareable run URLs, production deploy |

## Deployment

Short version:

1. Push to GitHub.
2. Import into Replit from the GitHub URL.
3. Click **Deploy** (Reserved VM recommended, ~$7/mo).
4. Add your custom domain and DNS CNAME record.

Other platforms that work without modification: **Render**, **Fly.io**, any platform that accepts a `requirements.txt` and a `PORT` environment variable.

## Citation

If you use GISEle Local in academic work, please cite the original GISEle methodology paper:

> Corigliano, S., Carnovali, T., Edeme, D., Merlo, M. (2020).
> _Holistic geospatial data-based procedure for electric network design and least-cost energy strategy._
> Energy for Sustainable Development, 58, 1–15.
> [doi.org/10.1016/j.esd.2020.06.008](https://doi.org/10.1016/j.esd.2020.06.008)

And reference this repository:

> Edeme, D. (2026). _GISEle Local: open-source low-voltage network design._
> https://github.com/darlainedeme/gisele-local

## Acknowledgments

The core LV routing algorithm and iterative load-flow convergence were written by **Aleksandar Dimovski** (Politecnico di Milano), originally for the ICCEP 2025 Lacor case study that ships as the default dataset. Methodology extensions are developed in **Hiba's master thesis** at Politecnico di Milano (Piacenza campus).

This web application and repository were assembled by **Darlain Edeme** in collaboration with the Politecnico di Milano electrical engineering group: **Marco Merlo** (supervisor), **Alberto Berizzi** (tutor), **Corrado Caminiti**.

The sample dataset (Lacor hospital area, Uganda) comes from the Politecnico di Milano partnership with St. Mary's Hospital Lacor and PCD (Politecnico Cooperazione e Sviluppo). OSM data via OpenStreetMap contributors.

## License

[MIT](LICENSE). Use it for anything, please attribute.

---

**Questions, ideas, bugs:** open an [issue](https://github.com/darlainedeme/gisele-local/issues) or reach out.
