# ⚡ GISEle Local

Open-source low-voltage electricity network design for field practitioners. Draw a polygon, fetch buildings and roads from OpenStreetMap, set demand by building type and MTF tier, then run a full LV network design in your browser — Steiner routing, conductor sizing, breaker selection, converged load flow. No GIS software required.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

---

## Installation

Python 3.11 or later required.

```bash
git clone https://github.com/darlainedeme/gisele-local.git
cd gisele-local

python -m venv gisele_env
# Windows
gisele_env\Scripts\activate
# Mac / Linux
source gisele_env/bin/activate

pip install -r requirements.txt
```

## Running

```bash
cd code
python app.py
```

Opens `http://localhost:8000` in your browser. On Windows you can double-click `code/launch.bat` instead.

## Usage

The app has three tabs in the left panel.

**Area tab**
- Draw a polygon on the map (up to 5 km²), or upload a `.geojson` / `.gpkg` boundary file.
- Click **Fetch OSM data** to pull buildings and roads from OpenStreetMap.
- Buildings are classified automatically from OSM tags: residential, commercial, industrial, hospital, school. Click any marker to override.
- Add missing roads (draw polyline) or buildings (click to place) if OSM coverage is incomplete.

**Run tab**
- Set demand per building class using MTF tiers (T1–T5). Each class has an independent tier selector.
- Adjust feeder count, capacity factor, and minimum voltage.
- Click **Run pipeline** (1–3 minutes).

**Results tab**
- Cable length, minimum voltage, transformer size, feeder count.
- Feeders drawn on the map: color = feeder ID, line thickness = conductor cross-section.

### Sample dataset

`data/` contains the Lacor hospital area in northern Uganda (St. Mary's Hospital Lacor). Load it with the "Load Lacor sample" link in the Area tab to run without drawing a polygon first.

To use your own static data instead of the OSM fetch, replace the files in `data/` with files of the same names and column structure.

### Password protection

To restrict who can run the pipeline (e.g. on a shared host):

```bash
# Windows
set GISELE_PASSWORD=your_secret
python app.py

# Mac / Linux
GISELE_PASSWORD=your_secret python app.py
```

A password field appears in the sidebar. All fetch and run calls require it.

## MTF demand tiers

| Tier | Residential | Commercial | Industrial | Hospital | School |
|------|-------------|------------|------------|----------|--------|
| T1   | 3 W         | 50 W       | 100 W      | 500 W    | 100 W  |
| T2   | 50 W        | 500 W      | 1 kW       | 1 kW     | 500 W  |
| T3   | 200 W       | 2 kW       | 5 kW       | 5 kW     | 2 kW   |
| T4   | 800 W       | 5 kW       | 15 kW      | 15 kW    | 5 kW   |
| T5   | 2 kW        | 10 kW      | 50 kW      | 30 kW    | 10 kW  |

Source: ESMAP Multi-Tier Framework for measuring energy access.

## Network design methodology

Adapted from the GISEle methodology (Corigliano et al., 2020).

| Stage | Description |
|-------|-------------|
| Load + reproject | Read inputs, auto-detect UTM zone from data centroid |
| Discretize roads | Split road network into 30 m segments |
| Intersection nodes | Add nodes at road crossings (planar graph) |
| Delaunay triangulation | Connect loads, road nodes, and substation; weight roads cheap |
| Steiner tree | Min-weight spanning tree connecting all loads to substation |
| Momentum computation | Each node carries `load × distance to root` |
| Feeder clustering | Recursive momentum-balanced bisection into N feeders |
| Per-feeder subtrees | Rebuild Steiner tree per feeder cluster |
| Cable sizing | Pandapower load flow; select conductors (NAYY 50/70/120/150 mm²) and breakers |
| Iterative convergence | Upgrade worst-bus conductor until Vmin ≥ threshold |

## Repository layout

```
gisele-local/
├── code/
│   ├── app.py            FastAPI server and API endpoints
│   ├── main.py           LV routing pipeline
│   ├── algorithms.py     Graph partitioning (Steiner tree, feeder bisection)
│   ├── launch.bat        Windows launcher
│   └── static/           Frontend (HTML, CSS, JS)
├── data/                 Lacor sample dataset
│   ├── loads.gpkg        Demand points — column: P [kW]
│   ├── substation.gpkg   LV root node
│   ├── roads.shp         Road network
│   ├── buildings.shp     Building footprints (display only)
│   └── study_area.shp    Spatial boundary
├── requirements.txt
└── LICENSE
```

## Citation

If you use GISEle Local in academic work, please cite the original methodology paper:

> Corigliano, S., Carnovali, T., Edeme, D., Merlo, M. (2020).
> *Holistic geospatial data-based procedure for electric network design and least-cost energy strategy.*
> Energy for Sustainable Development, 58, 1–15.
> https://doi.org/10.1016/j.esd.2020.06.008

And reference this repository:

> Edeme, D. (2026). *GISEle Local: open-source low-voltage network design.*
> https://github.com/darlainedeme/gisele-local

## Acknowledgments

The LV routing algorithm and load-flow convergence loop were written by **Aleksandar Dimovski** (Politecnico di Milano) for the ICCEP 2025 Lacor case study. Methodology extensions are developed as part of a master thesis at Politecnico di Milano by **Hiba Sawan**.

The web application was built by **Darlain Edeme** with the Politecnico di Milano electrical engineering group: **Marco Merlo** (supervisor), **Alberto Berizzi** (tutor), **Corrado Caminiti**.

The Lacor dataset comes from the Politecnico di Milano partnership with St. Mary's Hospital Lacor and PCD. Building and road data via OpenStreetMap contributors.

## License

[MIT](LICENSE)
