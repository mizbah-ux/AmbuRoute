# backend/routing.py
import joblib
import pandas as pd
import math
from datetime import datetime
from networkx import astar_path
from networkx import Graph

MODEL_INFO_PATH = None  # set by caller

def load_model(info_path):
    global MODEL_INFO_PATH, MODEL_PACK
    MODEL_INFO_PATH = info_path
    MODEL_PACK = joblib.load(MODEL_INFO_PATH)
    # MODEL_PACK is a dict with 'model' and 'feature_columns'
    return MODEL_PACK

def make_feature_row(hour, day, weather, incident_flag, temp, segment_id, feature_columns):
    # Build a DataFrame with 1 row matching feature_columns
    row = {}
    # base numeric
    row['hour'] = hour
    row['day'] = day
    row['temp'] = temp
    row['incident_flag'] = incident_flag
    # weather categories => create columns like weather_clear, weather_rain
    weather_col = f'weather_{weather}'
    row[weather_col] = 1
    # segment one hot
    seg_col = f'seg_{segment_id}'
    row[seg_col] = 1
    # Initialize DataFrame and reindex to feature_columns
    df = pd.DataFrame([row]).fillna(0.0)
    df = df.reindex(columns=feature_columns, fill_value=0.0)
    return df

def predict_density_for_segment(segment_id, departure_time_iso, model_pack, default_weather='clear', default_temp=28.0, default_incident=0):
    ts = pd.to_datetime(departure_time_iso)
    hour = ts.hour
    day = ts.dayofweek
    features = make_feature_row(hour, day, default_weather, default_incident, default_temp, segment_id, model_pack['feature_columns'])
    pred = model_pack['model'].predict(features)[0]
    pred = float(max(0.0, min(100.0, pred)))
    return pred

def edge_travel_time_seconds(length_m, speed_kph, density_pred, alpha=1.0):
    length_km = length_m / 1000.0
    base_hours = length_km / max(1e-6, speed_kph)
    density_factor = 1.0 + alpha * (density_pred / 100.0)
    travel_hours = base_hours * density_factor
    return travel_hours * 3600.0

def compute_route_networkx(G: Graph, start, end, departure_time_iso, model_pack):
    # Heuristic: straight-line (Haversine) / max_speed (take max edge speed)
    def haversine(a_lat, a_lon, b_lat, b_lon):
        R = 6371.0
        lat1, lon1, lat2, lon2 = map(math.radians, [a_lat,a_lon,b_lat,b_lon])
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        aa = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
        c = 2*math.atan2(math.sqrt(aa), math.sqrt(1-aa))
        return R * c  # km

    max_speed = max((attrs.get('speed_limit_kph',40) for u,v,attrs in G.edges(data=True)), default=60)

    def heuristic(u, v):
        ua = G.nodes[u]
        va = G.nodes[v]
        if 'lat' in ua and 'lon' in ua and 'lat' in va and 'lon' in va:
            km = haversine(ua['lat'], ua['lon'], va['lat'], va['lon'])
            # optimistic travel time in seconds
            return (km / max_speed) * 3600.0
        return 0.0

    # Precompute predictions for all segments in graph edges (cache)
    seg_ids = []
    edge_map = {}
    for u,v,attrs in G.edges(data=True):
        seg = attrs.get('segment_id')
        if seg:
            seg_ids.append(seg)
            edge_map[(u,v)] = attrs
            edge_map[(v,u)] = attrs

    # batch predict all segments (simple loop since small)
    seg_to_pred = {}
    for seg in set(seg_ids):
        seg_to_pred[seg] = predict_density_for_segment(seg, departure_time_iso, model_pack)

    # define weight function for NetworkX that uses precomputed predictions
    def edge_cost(u, v, attrs):
        seg = attrs.get('segment_id')
        pred = seg_to_pred.get(seg, 0.0)
        return edge_travel_time_seconds(attrs['length_m'], attrs.get('speed_limit_kph',40), pred)

    # Use NetworkX A* with custom weight via lambda capturing edge_cost
    path = astar_path(G, start, end, heuristic=heuristic, weight=lambda uu,vv,attrs: edge_cost(uu,vv,attrs))
    # compute total cost
    total_seconds = 0.0
    path_edges = []
    for a,b in zip(path, path[1:]):
        attrs = G[a][b]
        cost = edge_cost(a,b,attrs)
        total_seconds += cost
        path_edges.append({
            'u': a, 'v': b,
            'segment_id': attrs.get('segment_id'),
            'length_m': attrs.get('length_m'),
            'speed_limit_kph': attrs.get('speed_limit_kph'),
            'pred_density': seg_to_pred.get(attrs.get('segment_id'), None),
            'travel_time_sec': cost
        })

    return {
        'path_nodes': path,
        'total_travel_time_sec': total_seconds,
        'edges': path_edges
    }
