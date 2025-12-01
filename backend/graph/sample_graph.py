import networkx as nx

def create_sample_graph():
    """
    Creates a small demo graph with nodes A–F.
    Each edge has lat/lon geometry so the frontend can draw polylines.
    """

    G = nx.DiGraph()

    # Node coordinates (lat, lon)
    coords = {
        "A": (12.9716, 77.5946),
        "B": (12.9726, 77.6000),
        "C": (12.9660, 77.5970),
        "D": (12.9600, 77.5900),
        "E": (12.9550, 77.5960),
        "F": (12.9640, 77.6050),
    }

    # Add nodes to graph
    for node, (lat, lon) in coords.items():
        G.add_node(node, lat=lat, lon=lon)

    # Add edges (each edge has a geometry)
    def add_edge(u, v):
        lat_u, lon_u = coords[u]
        lat_v, lon_v = coords[v]
        G.add_edge(u, v, geometry=[(lat_u, lon_u), (lat_v, lon_v)], length=1.0)

    edges = [
        ("A", "B"), ("B", "C"), ("C", "D"),
        ("D", "E"), ("A", "C"), ("B", "D"),
        ("C", "E"), ("A", "F"), ("F", "E")
    ]

    for u, v in edges:
        add_edge(u, v)
        add_edge(v, u)  # make bidirectional

    return G
