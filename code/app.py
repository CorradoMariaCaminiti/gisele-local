"""
FastAPI backend for GISEle Local.

Local:
    python app.py
Then open http://localhost:8000

Replit / production:
    The PORT env var is set by the host, the app binds 0.0.0.0:$PORT.
"""
import io
import json
import os
import threading
import time
import uuid
import webbrowser
from collections import deque
from contextlib import redirect_stdout
from pathlib import Path
from typing import Optional

import geopandas as gpd
import pandas as pd
import requests as http_requests
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pyproj import Transformer
from pydantic import BaseModel
from shapely.geometry import Point, shape

from main import run_pipeline

# ---------- config ----------
GISELE_PASSWORD = os.environ.get("GISELE_PASSWORD", "")

# ---------- paths ----------
CODE_DIR = Path(__file__).resolve().parent
REPO_ROOT = CODE_DIR.parent
DATA_DIR = REPO_ROOT / "data"
OUTPUT_DIR = CODE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)
STATIC_DIR = CODE_DIR / "static"

# Per-layer human-readable metadata. Edit only here, the frontend reads from /api/inputs.
LAYER_SPECS = {
    "loads": {
        "file": "loads.gpkg",
        "description": "Building-level electricity demand points. Each marker is one connection sized by P [kW]. Replace data/loads.gpkg with your own to design a different area.",
    },
    "substation": {
        "file": "substation.gpkg",
        "description": "LV root node, the secondary side of the MV/LV transformer where every feeder originates.",
    },
    "roads": {
        "file": "roads.shp",
        "description": "Road network inside the study area. Cables prefer to follow roads, so road weight in the routing graph is heavily discounted.",
    },
    "buildings": {
        "file": "buildings.shp",
        "description": "Building footprints, used for visual context only. Not consumed by the routing.",
    },
    "study_area": {
        "file": "study_area.shp",
        "description": "Spatial boundary of the analysis. The pipeline assumes all loads and roads live inside this polygon.",
    },
}

# ---------- app ----------
app = FastAPI(title="GISEle Local", version="0.3.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ---------- in-memory state ----------
_state = {"result": None, "log": "", "running": False, "active_data_dir": None}

# ---------- simple in-memory rate limit ----------
RUN_LIMIT_PER_HOUR = int(os.environ.get("RUN_LIMIT_PER_HOUR", "5"))
_run_history: dict[str, deque] = {}


def _check_password(request: Request) -> None:
    if not GISELE_PASSWORD:
        return
    auth = request.headers.get("Authorization", "")
    if auth != f"Bearer {GISELE_PASSWORD}":
        raise HTTPException(status_code=401, detail="Unauthorized. Provide the correct password.")


# Full MTF tier table — all six building classes × five tiers.
# Dimensions: peak_kw (for cable sizing), energy_kwh_day, hours_day (supply), reliability_outages_month.
# Source: SE4All / ESMAP Multi-Tier Framework for Energy Access (household tiers from ESMAP 2015;
# non-household tiers adapted for productive use and community facilities).
MTF_TIERS: dict = {
    "residential": {
        "T1": {"peak_kw": 0.003, "energy_kwh_day": 0.012, "hours_day":  4, "reliability_outages_month": None, "description": "Task lighting + phone charging only"},
        "T2": {"peak_kw": 0.050, "energy_kwh_day": 0.200, "hours_day":  4, "reliability_outages_month": 14,   "description": "General lighting, phone, radio"},
        "T3": {"peak_kw": 0.200, "energy_kwh_day": 1.000, "hours_day":  8, "reliability_outages_month": 3,    "description": "Fan, small TV, productive use possible"},
        "T4": {"peak_kw": 0.800, "energy_kwh_day": 3.400, "hours_day": 16, "reliability_outages_month": 1,    "description": "Medium appliances, refrigerator"},
        "T5": {"peak_kw": 2.000, "energy_kwh_day": 8.200, "hours_day": 23, "reliability_outages_month": 0,    "description": "Full household load, no meaningful limits"},
    },
    "commercial": {
        "T1": {"peak_kw": 0.100, "energy_kwh_day": 0.8,   "hours_day":  8, "reliability_outages_month": None, "description": "Basic shop lighting"},
        "T2": {"peak_kw": 0.500, "energy_kwh_day": 4.0,   "hours_day":  8, "reliability_outages_month": 14,   "description": "Refrigeration, small equipment, POS"},
        "T3": {"peak_kw": 2.000, "energy_kwh_day": 16.0,  "hours_day":  8, "reliability_outages_month": 3,    "description": "Workshop machinery, AC, water pump"},
        "T4": {"peak_kw": 8.000, "energy_kwh_day": 64.0,  "hours_day": 10, "reliability_outages_month": 1,    "description": "Heavy commercial / agro-processing"},
        "T5": {"peak_kw": 20.00, "energy_kwh_day": 160.0, "hours_day": 10, "reliability_outages_month": 0,    "description": "Industrial-scale commercial"},
    },
    "industrial": {
        "T1": {"peak_kw": 0.200, "energy_kwh_day": 1.6,   "hours_day":  8, "reliability_outages_month": None, "description": "Basic workshop lighting"},
        "T2": {"peak_kw": 1.000, "energy_kwh_day": 8.0,   "hours_day":  8, "reliability_outages_month": 14,   "description": "Small motors, welding equipment"},
        "T3": {"peak_kw": 5.000, "energy_kwh_day": 40.0,  "hours_day":  8, "reliability_outages_month": 3,    "description": "Mid-scale machinery"},
        "T4": {"peak_kw": 20.00, "energy_kwh_day": 160.0, "hours_day": 10, "reliability_outages_month": 1,    "description": "Heavy industrial operations"},
        "T5": {"peak_kw": 50.00, "energy_kwh_day": 400.0, "hours_day": 12, "reliability_outages_month": 0,    "description": "Large industrial plant"},
    },
    "hospital": {
        "T1": {"peak_kw": 0.100, "energy_kwh_day": 1.2,   "hours_day": 12, "reliability_outages_month": None, "description": "Basic lighting, phone charging"},
        "T2": {"peak_kw": 1.000, "energy_kwh_day": 15.0,  "hours_day": 15, "reliability_outages_month": 3,    "description": "Vaccine refrigeration, basic instruments"},
        "T3": {"peak_kw": 5.000, "energy_kwh_day": 80.0,  "hours_day": 16, "reliability_outages_month": 1,    "description": "Lab, surgical lighting, sterilization"},
        "T4": {"peak_kw": 15.00, "energy_kwh_day": 240.0, "hours_day": 16, "reliability_outages_month": 0,    "description": "Full district hospital operations"},
        "T5": {"peak_kw": 30.00, "energy_kwh_day": 600.0, "hours_day": 24, "reliability_outages_month": 0,    "description": "Referral hospital, 24/7 uninterrupted supply"},
    },
    "school": {
        "T1": {"peak_kw": 0.050, "energy_kwh_day": 0.3,   "hours_day":  6, "reliability_outages_month": None, "description": "Basic classroom lighting"},
        "T2": {"peak_kw": 0.500, "energy_kwh_day": 3.0,   "hours_day":  6, "reliability_outages_month": 14,   "description": "Computers, projector"},
        "T3": {"peak_kw": 2.000, "energy_kwh_day": 16.0,  "hours_day":  8, "reliability_outages_month": 3,    "description": "AC, lab equipment, library"},
        "T4": {"peak_kw": 5.000, "energy_kwh_day": 40.0,  "hours_day":  8, "reliability_outages_month": 1,    "description": "Full school facilities"},
        "T5": {"peak_kw": 10.00, "energy_kwh_day": 80.0,  "hours_day": 10, "reliability_outages_month": 0,    "description": "Large campus with boarding"},
    },
    "unknown": {
        "T1": {"peak_kw": 0.003, "energy_kwh_day": 0.012, "hours_day":  4, "reliability_outages_month": None, "description": "Assumed residential T1"},
        "T2": {"peak_kw": 0.050, "energy_kwh_day": 0.200, "hours_day":  4, "reliability_outages_month": 14,   "description": "Assumed residential T2"},
        "T3": {"peak_kw": 0.200, "energy_kwh_day": 1.000, "hours_day":  8, "reliability_outages_month": 3,    "description": "Assumed residential T3"},
        "T4": {"peak_kw": 0.800, "energy_kwh_day": 3.400, "hours_day": 16, "reliability_outages_month": 1,    "description": "Assumed residential T4"},
        "T5": {"peak_kw": 2.000, "energy_kwh_day": 8.200, "hours_day": 23, "reliability_outages_month": 0,    "description": "Assumed residential T5"},
    },
}


def _mtf_attrs(bclass: str, tier: str) -> dict:
    """Return MTF attribute dict for a class+tier, falling back to T2/unknown."""
    tier = tier if tier in ("T1", "T2", "T3", "T4", "T5") else "T2"
    return MTF_TIERS.get(bclass, MTF_TIERS["unknown"])[tier]


def _classify_building(tags: dict) -> str:
    btype = tags.get("building", "")
    amenity = tags.get("amenity", "")
    if btype in ("residential", "house", "apartments", "detached", "terrace", "semidetached_house"):
        return "residential"
    if btype in ("commercial", "retail", "office", "supermarket") or "office" in tags or "shop" in tags:
        return "commercial"
    if btype in ("industrial", "warehouse", "factory"):
        return "industrial"
    if btype == "hospital" or amenity == "hospital" or "healthcare" in tags:
        return "hospital"
    if btype in ("school", "university", "college") or amenity in ("school", "university", "college"):
        return "school"
    return "unknown"


def _check_rate_limit(client_ip: str) -> None:
    now = time.time()
    hour_ago = now - 3600
    history = _run_history.setdefault(client_ip, deque())
    while history and history[0] < hour_ago:
        history.popleft()
    if len(history) >= RUN_LIMIT_PER_HOUR:
        retry_in = int(history[0] + 3600 - now)
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit reached ({RUN_LIMIT_PER_HOUR} runs/hour). Retry in {retry_in}s.",
        )
    history.append(now)


def _active_data_dir() -> Path:
    if _state["active_data_dir"]:
        return Path(_state["active_data_dir"])
    return DATA_DIR


# ---------- models ----------
class RunParams(BaseModel):
    n_feeders: int = 5
    CF: float = 0.6
    Vm_min: float = 0.95
    target_crs: Optional[str] = None
    substation_lon: Optional[float] = None
    substation_lat: Optional[float] = None
    tiers: dict = {}             # {building_class: tier_label} e.g. {"residential":"T1","industrial":"T3"}
    class_overrides: dict = {}   # osm_way_id (str) → new building class


class FetchAreaParams(BaseModel):
    polygon: dict
    tiers: dict = {}             # {building_class: tier_label}; defaults to T2 for missing classes
    substation_lon: Optional[float] = None
    substation_lat: Optional[float] = None


class AddFeaturesParams(BaseModel):
    buildings: list = []  # [{lon, lat, building_class, tier}]
    roads: list = []      # [GeoJSON LineString geometry dicts]


# ---------- helpers ----------
def _layer_to_geojson(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        gdf = gpd.read_file(str(path))
        if gdf.crs is None:
            return None
        gdf = gdf.to_crs("EPSG:4326")
        return json.loads(gdf.to_json())
    except Exception as e:
        return {"error": str(e)}


# ---------- routes ----------
@app.get("/api/config")
def get_config():
    return {"password_required": bool(GISELE_PASSWORD)}


@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "running": _state["running"]}


@app.get("/api/inputs")
def get_inputs():
    """Return input layers as GeoJSON, with per-layer metadata for the UI."""
    out = {}
    for name, spec in LAYER_SPECS.items():
        path = _active_data_dir() / spec["file"]
        geojson = _layer_to_geojson(path)
        features = (geojson or {}).get("features", []) if isinstance(geojson, dict) else []
        out[name] = {
            "geojson": geojson,
            "description": spec["description"],
            "filename": spec["file"],
            "feature_count": len(features),
        }
    return out


@app.post("/api/run")
def run_pipeline_endpoint(params: RunParams, request: Request):
    _check_password(request)
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip)

    if _state["running"]:
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress. Wait for it to finish.")

    # If user moved the substation marker, overwrite substation.gpkg before running
    if params.substation_lon is not None and params.substation_lat is not None:
        active_dir = _active_data_dir()
        ss_path = active_dir / "substation.gpkg"
        if ss_path.exists() or _state["active_data_dir"]:
            ss_override = gpd.GeoDataFrame(
                {"P [kW]": [0.0]},
                geometry=[Point(params.substation_lon, params.substation_lat)],
                crs="EPSG:4326",
            )
            ss_override.to_file(str(ss_path), driver="GPKG")

    # Apply per-building class overrides before running
    if params.class_overrides:
        loads_path = _active_data_dir() / "loads.gpkg"
        if loads_path.exists():
            try:
                loads_gdf = gpd.read_file(str(loads_path))
                if "osm_way_id" in loads_gdf.columns:
                    run_tiers = {k: v for k, v in params.tiers.items() if v in ("T1","T2","T3","T4","T5")}
                    for way_id, new_class in params.class_overrides.items():
                        tier_for_class = run_tiers.get(new_class, "T2")
                        attrs = _mtf_attrs(new_class, tier_for_class)
                        mask = loads_gdf["osm_way_id"].astype(str) == str(way_id)
                        loads_gdf.loc[mask, "P [kW]"] = attrs["peak_kw"]
                        loads_gdf.loc[mask, "building_class"] = new_class
                        if "energy_kwh_day" in loads_gdf.columns:
                            loads_gdf.loc[mask, "energy_kwh_day"] = attrs["energy_kwh_day"]
                        if "hours_day" in loads_gdf.columns:
                            loads_gdf.loc[mask, "hours_day"] = attrs["hours_day"]
                    loads_gdf.to_file(str(loads_path), driver="GPKG")
            except Exception:
                pass  # non-critical; proceed with original loads

    _state["running"] = True
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            result = run_pipeline(
                data_dir=_active_data_dir(),
                output_dir=OUTPUT_DIR,
                n_feeders=params.n_feeders,
                CF=params.CF,
                Vm_min=params.Vm_min,
                target_crs=params.target_crs or None,
            )
        _state["result"] = result
        _state["log"] = buf.getvalue()
        return {"status": "ok"}
    except IndexError as e:
        msg = (
            "Network partitioning failed — the Steiner tree could not be split into the requested "
            f"number of feeders (n_feeders={params.n_feeders}). Try reducing the feeder count, "
            "or fetch a larger area with more buildings."
        )
        _state["log"] = buf.getvalue() + f"\n\nERROR: {e}\n{msg}"
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": msg, "log": _state["log"]},
        )
    except Exception as e:
        _state["log"] = buf.getvalue() + f"\n\nERROR: {e}"
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": str(e), "log": _state["log"]},
        )
    finally:
        _state["running"] = False


@app.get("/api/results")
def get_results():
    """Return latest results: summary metrics + result layers as GeoJSON."""
    if not _state["result"]:
        return {"status": "no_run", "summary": None, "layers": {}, "log": ""}

    r = _state["result"]
    summary = {
        k: v
        for k, v in r.items()
        if k
        not in {
            "all_points",
            "E_DT",
            "steiner",
            "clusters",
            "feeders",
            "feeders_before",
            "fixed_roads",
            "points",
        }
    }
    layers = {}
    for layer_key in ("feeders", "steiner", "clusters", "all_points"):
        path = r.get(layer_key)
        if path:
            layers[layer_key] = _layer_to_geojson(Path(path))
    return {
        "status": "ok",
        "summary": summary,
        "layers": layers,
        "log": _state["log"],
    }


# ---------- fetch-area ----------
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
]
MAX_AREA_SQM = 5_000_000  # 5 km² hard cap


def _overpass_query(query: str) -> dict:
    """Try each Overpass mirror in order; raise HTTPException if all fail."""
    last_err = "no mirrors tried"
    for url in OVERPASS_MIRRORS:
        try:
            resp = http_requests.post(
                url,
                data={"data": query},
                headers={"Accept": "application/json"},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            last_err = f"{url}: {e}"
            continue
    raise HTTPException(status_code=502, detail=f"All Overpass mirrors failed. Last error: {last_err}")


@app.post("/api/fetch-area")
def fetch_area(params: FetchAreaParams, request: Request):
    _check_password(request)
    poly_shape = shape(params.polygon)

    # --- Area cap check (reproject to UTM for accurate area) ---
    centroid_wgs = poly_shape.centroid
    zone = int((centroid_wgs.x + 180) / 6) + 1
    utm_epsg = 32600 + zone if centroid_wgs.y >= 0 else 32700 + zone
    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{utm_epsg}", always_xy=True)
    coords_utm = [transformer.transform(lon, lat) for lon, lat in poly_shape.exterior.coords]
    from shapely.geometry import Polygon as ShapelyPolygon
    area_sqm = ShapelyPolygon(coords_utm).area
    if area_sqm > MAX_AREA_SQM:
        raise HTTPException(
            status_code=400,
            detail=f"Area too large ({area_sqm/1e6:.2f} km²). Maximum is 5 km². Zoom in and redraw."
        )

    # --- Build bounding box for Overpass query (more reliable than poly: filter) ---
    west, south, east, north = poly_shape.bounds  # (minx, miny, maxx, maxy)
    bbox = f"{south},{west},{north},{east}"

    overpass_query = f"""
[out:json][timeout:60][bbox:{bbox}];
(
  way["building"];
  way["highway"~"^(residential|primary|secondary|tertiary|unclassified|service|track|path)$"];
);
out geom;
"""

    osm_data = _overpass_query(overpass_query)

    # --- Parse OSM response into buildings and roads ---
    # tuple: (lon, lat, peak_kw, bclass, way_id, energy_kwh_day, hours_day, original_class, mtf_tier)
    building_points = []
    road_lines = []
    tiers_map = {k: v for k, v in params.tiers.items() if v in ("T1","T2","T3","T4","T5")}

    from shapely.geometry import Polygon as SP, LineString as SL
    for element in osm_data.get("elements", []):
        if element.get("type") != "way" or "geometry" not in element:
            continue
        geom_coords = [(n["lon"], n["lat"]) for n in element["geometry"]]
        if len(geom_coords) < 2:
            continue
        tags = element.get("tags", {})
        if "building" in tags:
            if len(geom_coords) >= 3:
                centroid = SP(geom_coords).centroid
                if poly_shape.contains(centroid):
                    original_class = _classify_building(tags)
                    # Unidentified buildings treated as residential (assumption stored separately)
                    bclass = "residential" if original_class == "unknown" else original_class
                    bclass_tier = tiers_map.get(bclass, "T2")
                    way_id = str(element.get("id", ""))
                    attrs = _mtf_attrs(bclass, bclass_tier)
                    building_points.append((
                        centroid.x, centroid.y,
                        attrs["peak_kw"], bclass, way_id,
                        attrs["energy_kwh_day"], attrs["hours_day"],
                        original_class, bclass_tier,
                    ))
        elif "highway" in tags:
            line = SL(geom_coords)
            if poly_shape.intersects(line):
                road_lines.append(line)

    if not building_points:
        raise HTTPException(status_code=404, detail="No buildings found in this area. Try a different location or a larger polygon.")
    if not road_lines:
        raise HTTPException(status_code=404, detail="No roads found in this area. The pipeline requires roads to route cables along.")

    # --- Substation: user-placed or auto-centroid ---
    if params.substation_lon is not None and params.substation_lat is not None:
        ss_lon, ss_lat = params.substation_lon, params.substation_lat
    else:
        ss_lon = sum(b[0] for b in building_points) / len(building_points)
        ss_lat = sum(b[1] for b in building_points) / len(building_points)

    # --- Save to data/runs/<run_id>/ ---
    run_id = uuid.uuid4().hex[:8]
    run_dir = REPO_ROOT / "data" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # loads.gpkg — full MTF attributes + original_class for assumed-residential tracking
    loads_gdf = gpd.GeoDataFrame(
        {
            "P [kW]":          [b[2] for b in building_points],
            "building_class":  [b[3] for b in building_points],
            "osm_way_id":      [b[4] for b in building_points],
            "energy_kwh_day":  [b[5] for b in building_points],
            "hours_day":       [b[6] for b in building_points],
            "original_class":  [b[7] for b in building_points],
            "mtf_tier":        [b[8] for b in building_points],
        },
        geometry=[Point(b[0], b[1]) for b in building_points],
        crs="EPSG:4326",
    )
    loads_gdf.to_file(str(run_dir / "loads.gpkg"), driver="GPKG")

    # substation.gpkg
    ss_gdf = gpd.GeoDataFrame(
        {"P [kW]": [0.0]},
        geometry=[Point(ss_lon, ss_lat)],
        crs="EPSG:4326",
    )
    ss_gdf.to_file(str(run_dir / "substation.gpkg"), driver="GPKG")

    # roads.shp
    roads_gdf = gpd.GeoDataFrame(geometry=road_lines, crs="EPSG:4326")
    roads_gdf.to_file(str(run_dir / "roads.shp"))

    # study_area.shp (the drawn polygon, for display)
    sa_gdf = gpd.GeoDataFrame(geometry=[poly_shape], crs="EPSG:4326")
    sa_gdf.to_file(str(run_dir / "study_area.shp"))

    # --- Activate this run folder ---
    _state["active_data_dir"] = str(run_dir)

    return {
        "run_id": run_id,
        "n_buildings": len(building_points),
        "n_road_segments": len(road_lines),
        "area_km2": round(area_sqm / 1e6, 3),
        "substation_auto": params.substation_lon is None,
        "substation": {"lon": ss_lon, "lat": ss_lat},
        "class_counts": {c: sum(1 for b in building_points if b[3] == c)
                         for c in ("residential","commercial","industrial","hospital","school")},
        "assumed_residential_count": sum(1 for b in building_points if b[7] == "unknown"),
        "loads_geojson": json.loads(loads_gdf.to_json()),
        "roads_geojson": json.loads(roads_gdf.to_json()),
        "substation_geojson": json.loads(ss_gdf.to_json()),
    }


@app.post("/api/add-features")
def add_features(params: AddFeaturesParams, request: Request):
    _check_password(request)
    if not _state["active_data_dir"]:
        raise HTTPException(status_code=400, detail="Fetch an area first before adding features manually.")

    active_dir = _active_data_dir()
    added_buildings = 0
    added_roads = 0

    if params.buildings:
        loads_path = active_dir / "loads.gpkg"
        existing = gpd.read_file(str(loads_path)) if loads_path.exists() else gpd.GeoDataFrame({"P [kW]": []}, geometry=[], crs="EPSG:4326")
        new_rows, new_geoms = [], []
        for b in params.buildings:
            bclass = b.get("building_class", "residential")
            tier = b.get("tier", "T2")
            if tier not in ("T1", "T2", "T3", "T4", "T5"):
                tier = "T2"
            attrs = _mtf_attrs(bclass, tier)
            new_rows.append({
                "P [kW]":         attrs["peak_kw"],
                "building_class": bclass,
                "osm_way_id":     None,
                "energy_kwh_day": attrs["energy_kwh_day"],
                "hours_day":      attrs["hours_day"],
                "original_class": bclass,  # manually placed → class is user-defined
                "mtf_tier":       tier,
            })
            new_geoms.append(Point(float(b["lon"]), float(b["lat"])))
        new_gdf = gpd.GeoDataFrame(new_rows, geometry=new_geoms, crs="EPSG:4326")
        combined = pd.concat([existing, new_gdf], ignore_index=True)
        gpd.GeoDataFrame(combined, geometry="geometry", crs="EPSG:4326").to_file(str(loads_path), driver="GPKG")
        added_buildings = len(params.buildings)

    if params.roads:
        from shapely.geometry import shape as sg_shape
        roads_path = active_dir / "roads.shp"
        existing_roads = gpd.read_file(str(roads_path)) if roads_path.exists() else gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
        new_lines = []
        for r in params.roads:
            try:
                new_lines.append(sg_shape(r))
            except Exception:
                pass
        if new_lines:
            new_roads = gpd.GeoDataFrame(geometry=new_lines, crs="EPSG:4326")
            combined_roads = pd.concat([existing_roads, new_roads], ignore_index=True)
            gpd.GeoDataFrame(combined_roads, geometry="geometry", crs="EPSG:4326").to_file(str(roads_path))
            added_roads = len(new_lines)

    return {"added_buildings": added_buildings, "added_roads": added_roads}


@app.post("/api/upload-area")
async def upload_area(file: UploadFile = File(...)):
    """Accept a GeoJSON or GPKG file containing a single polygon, return it as GeoJSON geometry."""
    import tempfile
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".geojson", ".json", ".gpkg"):
        raise HTTPException(status_code=400, detail="Only .geojson, .json, or .gpkg files accepted.")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        gdf = gpd.read_file(tmp_path)
        gdf = gdf.to_crs("EPSG:4326")
        if gdf.empty:
            raise HTTPException(status_code=400, detail="File contains no features.")
        geom = gdf.geometry.iloc[0]
        if geom.geom_type not in ("Polygon", "MultiPolygon"):
            raise HTTPException(status_code=400, detail=f"Expected a polygon, got {geom.geom_type}.")
        poly_geojson = json.loads(gdf.iloc[[0]].to_json())["features"][0]["geometry"]
        return {"polygon": poly_geojson, "feature_count": len(geom.exterior.coords)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not parse file: {e}")
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@app.post("/api/reset")
def reset_to_sample():
    _state["active_data_dir"] = None
    _state["result"] = None
    _state["log"] = ""
    return {"status": "ok"}


# ---------- entrypoint ----------
def _open_browser(port: int):
    time.sleep(1.5)
    try:
        webbrowser.open(f"http://localhost:{port}")
    except Exception:
        pass


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    if host in ("127.0.0.1", "localhost"):
        threading.Thread(target=_open_browser, args=(port,), daemon=True).start()
    else:
        print(f"GISEle Local listening on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
