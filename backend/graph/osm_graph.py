# backend/graph/osm_graph.py
import osmnx as ox

def load_real_graph(place_name="Bengaluru, India"):
    """
    Downloads (or loads) driving network for the place and adds edge travel times.
    Returns a NetworkX MultiDiGraph.
    """
    # Configure osmnx to use cache & not show logging too loudly
    ox.settings.use_cache = True
    ox.settings.log_console = False

    print(f"Loading OSM graph for: {place_name}  (this may take a minute on first run)")
    G = ox.graph_from_place(place_name, network_type="drive")
    # add edge speed (km/h) where possible and compute travel time (seconds)
    try:
        G = ox.add_edge_speeds(G)       # uses default speeds when missing
        G = ox.add_edge_travel_times(G) # travel_time in seconds
    except Exception as e:
        print("Warning: error adding speeds/travel times:", e)
    return G
