# backend/app_optimized.py
"""
Optimized FastAPI app for AmbuRoute demo.

Endpoints:
- GET  /            -> health check (reports if model loaded)
- POST /route       -> compute route using Dijkstra + batch predictions
- POST /reload_model-> reload model from disk (admin convenience)

Notes:
- Expects routing_optimized.py in the same package with functions:
    load_model(info_path) -> returns model_pack
    compute_route_dijkstra(G, start, end, departure_time_iso, model_pack, alpha=1.0) -> dict
- Expects graph.sample_graph.create_sample_graph() to provide the NetworkX graph.

Run:
uvicorn app_optimized:app --reload --port 8000
"""

import os
import traceback
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
import logging

# local modules
from graph.osm_graph import load_real_graph
import routing_optimized as routing_opt



logger = logging.getLogger("uvicorn.error")

app = FastAPI(
    title="AmbuRoute Demo - Optimized",
    description="Demo backend that uses ML-predicted traffic and Dijkstra routing.",
    version="1.0.0"
)

# Allow frontend dev server to call this backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # in production restrict origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.options("/route")
async def route_options():
    return {}


# Model path (relative to this file)
BASE_DIR = os.path.dirname(__file__)
MODEL_INFO = os.path.join(BASE_DIR, "model", "model.pkl")

# Load graph at startup
from graph.osm_graph import load_real_graph
from graph.sample_graph import create_sample_graph
G = create_sample_graph()




HOSPITALS = [
    {"id": "H1", "name": "City Trauma Center", "lat": 12.9712, "lon": 77.5960, "beds": 3},
    {"id": "H2", "name": "GreenLife Hospital", "lat": 12.9655, "lon": 77.6011, "beds": 0},
    {"id": "H3", "name": "Metro Emergency Care", "lat": 12.9580, "lon": 77.5905, "beds": 5},
    {"id": "H4", "name": "St. Martha’s Hospital", "lat": 12.9610, "lon": 77.5848, "beds": 2},
    {"id": "H5", "name": "Aster Emergency", "lat": 12.9725, "lon": 77.5800, "beds": 4},
    {"id": "H6", "name": "Fortis Trauma Center", "lat": 12.9740, "lon": 77.6050, "beds": 1},
]



# Global to hold loaded model pack
MODEL_PACK = None

def try_load_model():
    """Attempt to load model from MODEL_INFO. Returns (success_bool, message)."""
    global MODEL_PACK
    if not os.path.exists(MODEL_INFO):
        msg = f"Model file not found at {MODEL_INFO}. Run ml/gen_synthetic.py and ml/train.py first."
        logger.warning(msg)
        return False, msg
    try:
        MODEL_PACK = routing_opt.load_model(MODEL_INFO)
        msg = "Model loaded successfully."
        logger.info(msg)
        return True, msg
    except Exception as e:
        tb = traceback.format_exc()
        logger.exception("Failed to load model: %s", e)
        MODEL_PACK = None
        return False, f"Failed to load model: {e}\n{tb}"

# Try to load model on import
_loaded, _msg = try_load_model()

# Pydantic models for requests
class RouteRequest(BaseModel):
    start: str
    end: str
    departure_time: str
    alpha: Optional[float] = 1.0
    mode: Optional[str] = "dijkstra"   # ⭐ NEW


class ReloadResponse(BaseModel):
    success: bool
    message: str

@app.get("/")
def health():
    """
    Health endpoint. Reports whether the ML model is loaded and available.
    """
    return {
        "status": "ok",
        "model_loaded": MODEL_PACK is not None,
        "graph_nodes": list(G.nodes),
        "graph_edges_count": G.number_of_edges()
    }

@app.post("/route")
def route(req: RouteRequest):
    """
    Unified routing endpoint.
    - If graph is OSM (MultiDiGraph), use compute_route_osm and nearest node detection.
    - Else fallback to sample graph Dijkstra.
    """
    try:
        if MODEL_PACK is None:
            raise HTTPException(status_code=503, detail="Model not loaded")

        # --- Detect if graph is OSM (osmnx graph contains 'crs' in graph metadata)
        is_osm_graph = hasattr(G, 'graph') and 'crs' in G.graph

        if is_osm_graph:
            # import here to avoid dependency errors if user isn't using OSM mode
            from osmnx.distance import nearest_nodes

            # Convert start/end input into nearest OSM nodes
            def parse_or_find_node(token):
                # If "lat,lon" string
                if isinstance(token, str) and ',' in token:
                    try:
                        lat, lon = map(float, token.split(','))
                        return nearest_nodes(G, X=lon, Y=lat)
                    except:
                        pass

                # If user passed OSM node id (int)
                try:
                    return int(token)
                except:
                    # fallback — pick the first node
                    return list(G.nodes)[0]

            s_node = parse_or_find_node(req.start)
            e_node = parse_or_find_node(req.end)

            res = routing_opt.compute_route_osm(
                G, s_node, e_node,
                req.departure_time,
                MODEL_PACK,
                alpha=req.alpha
            )

        else:
            # OLD sample-graph logic (fallback mode)
            if req.start not in G.nodes or req.end not in G.nodes:
                raise HTTPException(status_code=400, detail="start or end invalid for sample graph")
            # ⭐ Use A* if selected, else Dijkstra
            if req.mode == "astar":
                res = routing_opt.compute_route_astar(
                    G, s_node if is_osm_graph else req.start,
                    e_node if is_osm_graph else req.end,
                    req.departure_time, MODEL_PACK, alpha=req.alpha
                )
            else:
                res = routing_opt.compute_route_dijkstra(
                    G, s_node if is_osm_graph else req.start,
                    e_node if is_osm_graph else req.end,
                    req.departure_time, MODEL_PACK, alpha=req.alpha
                )


        # Add minutes summary
        total_sec = res.get("total_travel_time_sec", 0.0)
        res["total_travel_time_min"] = round(total_sec / 60.0, 2)

        return res

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/hospitals")
def hospitals():
    return HOSPITALS


@app.post("/reload_model", response_model=ReloadResponse)
def reload_model():
    """
    Reload the ML model from disk. Useful after re-training without restarting the server.
    """
    success, message = try_load_model()
    return {"success": success, "message": message}
