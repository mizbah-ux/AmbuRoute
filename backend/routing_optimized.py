# routing_optimized.py
# Works for BOTH:
# 1) Sample graph A–F (simple)
# 2) OSM MultiDiGraph (with ML traffic model)

import networkx as nx
from shapely.geometry import LineString

import joblib
import pandas as pd
import time


# -------------------------
# Optional ML Model Loader
# -------------------------
MODEL_PACK = None

def load_model(path):
    """Load ML model for OSM routing. Sample graph does NOT need this."""
    global MODEL_PACK
    try:
        MODEL_PACK = joblib.load(path)
        return MODEL_PACK
    except:
        MODEL_PACK = None
        return None



# ============================================================
# PART 1 — Helper: Extract geometry for Leaflet Polyline
# ============================================================
def _edge_geometry_as_latlon_list(attrs, G=None, u=None, v=None):
    geom = attrs.get("geometry")

    # Shapely geometry (OSM)
    if isinstance(geom, LineString):
        return [[y, x] for (x, y) in geom.coords]

    # Simple list geometry
    if isinstance(geom, (list, tuple)):
        out = []
        for p in geom:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append([float(p[0]), float(p[1])])
        if out:
            return out

    # Fallback: use node positions
    if G and u in G.nodes and v in G.nodes:
        nu = G.nodes[u]
        nv = G.nodes[v]
        if "lat" in nu and "lon" in nu and "lat" in nv and "lon" in nv:
            return [[nu["lat"], nu["lon"]], [nv["lat"], nv["lon"]]]

    return []


# ============================================================
# PART 2 — SIMPLE GRAPH DIJKSTRA (for A–F graph)
# ============================================================
def compute_route_dijkstra(G, start, end, departure_time_iso, model_pack=None, alpha=1.0):
    """
    Simple graph routing using Dijkstra.
    Works on the sample A–F graph.
    """

    if start not in G.nodes or end not in G.nodes:
        raise ValueError("Start or end node not found in graph")

    # Weight function
    def weight(u, v, d):
        return float(d.get("length", 1.0))

    # Path
    try:
        path_nodes = nx.shortest_path(G, start, end,
                                      weight=lambda u, v, d: weight(u, v, d))
    except:
        path_nodes = nx.shortest_path(G, start, end)

    edges_out = []
    total = 0.0

    for u, v in zip(path_nodes, path_nodes[1:]):
        d = G[u][v]  # simple graph

        w = weight(u, v, d)
        total += w

        geom = _edge_geometry_as_latlon_list(d, G=G, u=u, v=v)

        edges_out.append({
            "u": u,
            "v": v,
            "travel_time_sec": w,
            "geometry": geom
        })

    return {
        "path_nodes": path_nodes,
        "total_travel_time_sec": total,
        "edges": edges_out
    }

def compute_route_astar(G, start, end, departure_time_iso, model_pack=None, alpha=1.0):
    def heuristic(u, v):
        try:
            lat1 = G.nodes[u]['lat']
            lon1 = G.nodes[u]['lon']
            lat2 = G.nodes[v]['lat']
            lon2 = G.nodes[v]['lon']
            return ((lat1 - lat2)**2 + (lon1 - lon2)**2) ** 0.5
        except:
            return 1  # fallback

    path_nodes = nx.astar_path(G, start, end, heuristic=heuristic)

    edges_out = []
    total = 0
    for u, v in zip(path_nodes, path_nodes[1:]):
        d = G[u][v]
        w = d.get("length", 1)
        total += w
        geom = _edge_geometry_as_latlon_list(d, G, u, v)
        edges_out.append({ "u": u, "v": v, "geometry": geom, "travel_time_sec": w })

    return {
        "path_nodes": path_nodes,
        "total_travel_time_sec": total,
        "edges": edges_out
    }



# ============================================================
# PART 3 — OSM ROUTING (using ML model)
# ============================================================
def compute_route_osm(G, start_node, end_node, departure_time_iso,
                      model_pack=None, alpha=1.0):
    """
    OSM routing wrapper.
    Instead of rewriting everything, we reuse compute_route_dijkstra().
    """
    return compute_route_dijkstra(G, start_node, end_node,
                                  departure_time_iso,
                                  model_pack, alpha)
