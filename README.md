# ⚡ GISEle Local

**Open-source low-voltage electricity network design.** Give it building loads, roads, and a substation. Get back a feeder layout with conductor sizes, breakers, and a converged load flow. No GIS software needed, runs in your browser.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900.svg?logo=leaflet&logoColor=white)](https://leafletjs.com/)

> **Live demo:** _coming soon at gisele.your-domain.tld_
> **Status:** v0.1 prototype, locked to the Lacor hospital case study. v1 will let users pick any area.

![GISEle Local screenshot](reference/Images/Solution_5_feeders_1.jpeg)
_Sample output: five LV feeders routed across the Lacor hospital area, conductor sizes chosen to satisfy a 0.95 pu minimum voltage._

---

## What this does

GISEle Local takes the geographic and electrical inputs of a settlement and produces a **complete LV network design** in a few minutes:

1. **Where the cables go.** Routes feeders along roads using a Steiner tree on a weighted graph (roads cheap, off-road expensive).
2. **How big the cables are.** Picks conductor cross-sections from a standard NAYY catalog (50, 70, 120, 150 mm²) based on the current each segment carries.
3. **What protection to install.** Sizes breakers from a standard series (60-800 A).
4. **Whether it actually works.** Runs a real pandapower load flow and iterates: if any bus drops below the voltage threshold, upgrade the worst-offender cable and retry. Until converged or until the algorithm gives up and tells you the area needs more feeders.

The interface is a local web app at `localhost:8000`. Click "Run pipeline", wait 1-3 minutes, see your network on a Leaflet map with feeders colored by cluster and line thickness scaled by conductor size.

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
# 1. Clone the repo
git clone https://github.com/darlainedeme/gisele-local.git
cd gisele-local

# 2. Install dependencies into a venv
python -m venv gisele_env
# Windows
gisele_env\Scripts\activate
# Mac/Linux
source gisele_env/bin/activate

pip install -r requirements.txt

# 3. Launch
cd code
python app.py
```

A browser tab opens at `http://localhost:8000`. Click **Run pipeline**. First run takes 1-3 minutes.

On Windows you can also double-click `code/launch.bat`.

## Try it online (Replit)

The same app is hosted on Replit so you don't need to install anything:

- **Live URL:** _coming soon_ (or your custom domain)
- **Cold start:** ~30 seconds if it's been idle
- **Run time:** 2-5 minutes per click (Replit shared CPU is slower than your laptop)
- **Rate limit:** 5 runs per IP per hour

If you want to deploy your own copy to Replit see [DEPLOY.md](DEPLOY.md).

## Repository layout

```
gisele-local/
├── README.md             ← you are here
├── LICENSE
├── requirements.txt
├── .gitignore
├── .replit               ← Replit deployment config
├── replit.nix            ← Replit system deps (gdal, geos, proj)
│
├── code/                 ← all source code
│   ├── app.py            ← FastAPI server, API endpoints
│   ├── main.py           ← LV routing pipeline
│   ├── algorithms.py     ← graph partitioning helpers
│   ├── launch.bat        ← Windows local launcher
│   ├── static/           ← frontend (index.html, style.css, app.js)
│   └── outputs/          ← pipeline outputs (gitignored)
│
├── data/ (at root)       ← input geospatial data for Lacor case
│   ├── Loads_final.gpkg
│   ├── substation.gpkg
│   ├── roads/
│   ├── buildings/
│   └── studyArea.*
│
├── reference/            ← background material (not used by the code)
│   ├── Lacor_year_data_V4_clean.xlsx   demand data
│   ├── linesTypes.xlsx                  cable catalog reference
│   ├── lv_network_documentation.docx    methodology writeup
│   ├── Presentations/                   methodology slides
│   └── Images/                          example renders from prior runs
│
├── docs/                 ← GitHub Pages landing
│   └── index.html
│
└── _others/              ← archived clutter (gitignored)
```

## Methodology in ten stages

Adapted from the GISEle methodology (Politecnico di Milano).

| # | Stage | What happens |
|---|---|---|
| 1 | Load + reproject | Read inputs, project to UTM 36N |
| 2 | Discretize roads | Split into 30 m segments |
| 3 | Intersection nodes | Add nodes at road crossings (planar graph) |
| 4 | Delaunay triangulation | Connect loads + streets + substation, weight roads cheap |
| 5 | Steiner tree | Min-weight tree connecting everything to substation |
| 6 | Compute momentum | Each node carries `load × distance to root` |
| 7 | Cluster into feeders | Recursive momentum-balanced bisection |
| 8 | Per-feeder subtrees | Rebuild Steiner trees per cluster |
| 9 | Initial cable sizing | Pandapower load flow, pick breakers + conductors |
| 10 | Iterative convergence | Upgrade worst-bus conductor until Vmin ≥ threshold |

The Methodology tab inside the app gives the full narrative.

## Deployment

See [DEPLOY.md](DEPLOY.md) for the full path from `git init` to a live URL on your custom domain via Replit.

Short version:

1. Push this repo to GitHub.
2. Import into Replit from the GitHub URL.
3. Click **Deploy** in Replit (Reserved VM is recommended for predictable performance, ~$7/mo).
4. In the deployment settings, add your custom domain. Add the CNAME record at your DNS provider that Replit gives you.
5. Wait for SSL provisioning.

Other deployment paths that work without modification: **Render**, **Fly.io**, any platform that runs a Python web app and accepts a `requirements.txt`.

## Roadmap

What this v0.1 does NOT do, but v1 will:

- **Pick any study area.** Today the area is hardcoded to Lacor. v1 will let you draw a polygon on the map, fetch buildings from OSM or Google Open Buildings on the fly, and start a fresh design anywhere.
- **Substation placement as a decision variable.** Today the substation location is an input. v1 will optimize it.
- **Productive-use overlays.** Crops, water, industry — datasets that change the load profile and justify infrastructure. Pulls from ESA datasets.
- **Cost modeling.** CAPEX, OPEX, tariff sensitivity, breakeven. Currently the optimization minimizes cable length, not money.
- **Profile time series.** Today everything is a single peak-load snapshot. v1 will accept hourly demand and choose conductors based on energy losses, not just peak current.

## Citation

If you use GISEle Local in academic work please cite the original GISEle methodology paper:

> Corigliano, S., Carnovali, T., Edeme, D., Merlo, M. (2020).
> _Holistic geospatial data-based procedure for electric network design and least-cost energy strategy._
> Energy for Sustainable Development, 58, 1-15.
> [doi.org/10.1016/j.esd.2020.06.008](https://doi.org/10.1016/j.esd.2020.06.008)

And reference this repository:

> Edeme, D. (2026). _GISEle Local: open-source low-voltage network design._
> https://github.com/darlainedeme/gisele-local

## Acknowledgments

The core LV routing algorithm and the iterative load-flow convergence loop were written by **Aleksandar Dimovski** (Politecnico di Milano) for the ICCEP 2025 Lacor case study. Methodology extensions are tracked in **Hiba's master thesis** at Politecnico di Milano (Piacenza campus).

This web app and the repository setup were assembled by **Darlain Edeme** in collaboration with the Politecnico di Milano electrical engineering group: **Marco Merlo** (supervisor), **Alberto Berizzi** (tutor), **Corrado Caminiti**.

Input data for the Lacor case comes from the Politecnico di Milano partnership with St. Mary's Hospital Lacor and PCD (Politecnico Cooperazione e Sviluppo). OSM data via OpenStreetMap contributors. Esri imagery via the World Imagery service.

## License

[MIT](LICENSE). Use it for anything, please attribute.

---

**Questions, ideas, bugs:** open an [issue](https://github.com/darlainedeme/gisele-local/issues) or reach out.
