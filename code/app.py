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
import webbrowser
from collections import deque
from contextlib import redirect_stdout
from pathlib import Path
from typing import Optional

import geopandas as gpd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from main import run_pipeline

# ---------- paths ----------
CODE_DIR = Path(__file__).resolve().parent
BASE_PATH = CODE_DIR.parent                     # project root, where input gpkg/shp live
OUTPUT_DIR = CODE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)
STATIC_DIR = CODE_DIR / "static"

# ---------- app ----------
app = FastAPI(title="GISEle Local", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ---------- in-memory state ----------
_state = {"result": None, "log": "", "running": False}

# ---------- simple in-memory rate limit ----------
# Protects /api/run from abuse on public deployments.
# Max RUN_LIMIT_PER_HOUR pipeline runs per IP per hour.
RUN_LIMIT_PER_HOUR = int(os.environ.get("RUN_LIMIT_PER_HOUR", "5"))
_run_history: dict[str, deque] = {}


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


# ---------- models ----------
class RunParams(BaseModel):
    n_feeders: int = 5
    CF: float = 0.6
    Vm_min: float = 0.95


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
@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "running": _state["running"]}


@app.get("/api/inputs")
def get_inputs():
    """Return input layers as GeoJSON. Includes per-layer metadata for the UI."""
    layers = {
        "loads": {
            "path": BASE_PATH / "Loads_final.gpkg",
            "description": "Building-level electricity demand points. Each marker is one connection sized by P [kW].",
            "count_hint": "189 demand points",
        },
        "substation": {
            "path": BASE_PATH / "substation.gpkg",
            "description": "LV root node — the secondary side of the MV/LV transformer, where every feeder originates.",
            "count_hint": "1 substation",
        },
        "roads": {
            "path": BASE_PATH / "roads",
            "description": "OSM road network inside the study area. Cables prefer to follow roads, so road weight in the routing graph is heavily discounted.",
            "count_hint": "20 road segments",
        },
        "buildings": {
            "path": BASE_PATH / "buildings" / "buildingLacorOSM.shp",
            "description": "OSM building footprints. Used for visual context only, not consumed by the routing.",
            "count_hint": "185 buildings",
        },
        "study_area": {
            "path": BASE_PATH / "studyArea.shp",
            "description": "Spatial boundary of the analysis. The pipeline assumes all loads and roads live inside this polygon.",
            "count_hint": "Lacor hospital area",
        },
    }
    out = {}
    for name, meta in layers.items():
        geojson = _layer_to_geojson(meta["path"])
        out[name] = {
            "geojson": geojson,
            "description": meta["description"],
            "count_hint": meta["count_hint"],
        }
    return out


@app.post("/api/run")
def run_pipeline_endpoint(params: RunParams, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip)

    if _state["running"]:
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress. Wait for it to finish.")

    _state["running"] = True
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            result = run_pipeline(
                base_path=BASE_PATH,
                output_dir=OUTPUT_DIR,
                n_feeders=params.n_feeders,
                CF=params.CF,
                Vm_min=params.Vm_min,
            )
        _state["result"] = result
        _state["log"] = buf.getvalue()
        return {"status": "ok"}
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
    # Only auto-open the browser when running locally
    if host in ("127.0.0.1", "localhost"):
        threading.Thread(target=_open_browser, args=(port,), daemon=True).start()
    else:
        print(f"GISEle Local listening on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
