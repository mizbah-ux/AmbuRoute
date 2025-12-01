"""
EcoTrash - Smart Waste Collection (Streamlit single-file app)

Features:
- Synthetic bin data generator (restaurants vs homes)
- ML regression to predict fill level (kg) from features (location type, day)
- Recyclable vs Non-recyclable classifier (extra feature)
- Greedy TSP / Nearest-neighbor route visiting only bins predicted >80% full
- Additional features: fuel cost, CO2 estimator, bin maintenance log, dynamic scheduling, cost summary
- UI: dynamic inputs (Truck Capacity, Start Location) using Streamlit

Run:
    pip install streamlit scikit-learn pandas numpy shapely
    streamlit run ecotrash.py
"""

import streamlit as st
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, accuracy_score
from shapely.geometry import Point
import math
import io
from datetime import datetime

st.set_page_config(layout="wide", page_title="EcoTrash — Smart Waste Collection", initial_sidebar_state="expanded")

# -------------------------
# Utilities
# -------------------------
def haversine(lat1, lon1, lat2, lon2):
    # returns distance in km between two lat/lon points
    R = 6371.0
    lat1r, lon1r, lat2r, lon2r = map(math.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2r - lat1r
    dlon = lon2r - lon1r
    a = math.sin(dlat/2)**2 + math.cos(lat1r)*math.cos(lat2r)*(math.sin(dlon/2)**2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def nearest_neighbor_route(start, points):
    """
    Simple greedy nearest-neighbor route:
    start: (lat, lon)
    points: list of dicts with 'lat','lon','id'
    returns ordered list of points (by id)
    """
    remaining = points.copy()
    route = []
    cur = {'lat': start[0], 'lon': start[1]}
    while remaining:
        # find nearest
        dists = [haversine(cur['lat'], cur['lon'], p['lat'], p['lon']) for p in remaining]
        idx = int(np.argmin(dists))
        route.append(remaining.pop(idx))
        cur = route[-1]
    return route

# -------------------------
# Synthetic Bin Data
# -------------------------
@st.cache_data
def generate_bins(n_bins=150, city_center=(12.9716, 77.5946), spread_km=8.0, seed=42):
    """Generate synthetic bin dataset (lat/lon, type, capacity_kg, historic_fill pattern)."""
    np.random.seed(seed)
    lats = city_center[0] + (np.random.randn(n_bins) * (spread_km/110.0))  # approx conversion
    lons = city_center[1] + (np.random.randn(n_bins) * (spread_km/110.0) / np.cos(math.radians(city_center[0])))
    types = np.random.choice(['Restaurant', 'Home'], size=n_bins, p=[0.25, 0.75])
    capacities = np.where(types == 'Restaurant', np.random.randint(80, 250, size=n_bins), np.random.randint(20, 80, size=n_bins))
    # baseline fill pattern by type & "busy" factor
    busy = np.random.rand(n_bins) * 0.4 + (types == 'Restaurant') * 0.3
    bins = []
    for i in range(n_bins):
        bins.append({
            'id': f'B{i:03d}',
            'lat': float(lats[i]),
            'lon': float(lons[i]),
            'type': types[i],
            'capacity_kg': int(capacities[i]),
            'busy_factor': round(float(busy[i]), 3),
            # maintenance flag probability
            'needs_maintenance': np.random.rand() < 0.05
        })
    return pd.DataFrame(bins)

bins_df = generate_bins(n_bins=160)

# -------------------------
# Create synthetic historical sample records for ML
# -------------------------
@st.cache_data
def create_history_for_bins(bins_df, days=60):
    rows = []
    for _, row in bins_df.iterrows():
        for day in range(days):
            dow = day % 7  # 0..6
            # baseline fill fraction (0..1) influenced by busy_factor and day-of-week (weekend less for restaurants)
            dow_factor = 1.0
            if row['type'] == 'Restaurant':
                dow_factor = 1.1 if dow in [4,5] else 0.9  # weekends busier (Fri/Sat)
            else:
                dow_factor = 0.95 if dow in [0] else 1.0  # Monday slightly lower for homes
            noise = np.random.randn() * 0.08
            fill_frac = np.clip(row['busy_factor'] * dow_factor + noise, 0.01, 1.0)
            fill_kg = float(round(fill_frac * row['capacity_kg'], 2))
            rows.append({
                'bin_id': row['id'],
                'lat': row['lat'],
                'lon': row['lon'],
                'type': row['type'],
                'capacity_kg': row['capacity_kg'],
                'day': day,
                'dow': dow,
                'busy_factor': row['busy_factor'],
                'fill_kg': fill_kg
            })
    return pd.DataFrame(rows)

hist_df = create_history_for_bins(bins_df, days=50)

# -------------------------
# ML: Regression to predict fill_kg
# -------------------------
@st.cache_data
def train_fill_predictor(hist_df):
    # features: one-hot for type, dow as cyclic, busy_factor, capacity
    df = hist_df.copy()
    df['dow_sin'] = np.sin(2 * np.pi * df['dow'] / 7)
    df['dow_cos'] = np.cos(2 * np.pi * df['dow'] / 7)
    # type encoding
    df['is_restaurant'] = (df['type'] == 'Restaurant').astype(int)
    X = df[['is_restaurant', 'dow_sin', 'dow_cos', 'busy_factor', 'capacity_kg']].values
    y = df['fill_kg'].values
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, random_state=1)
    model = LinearRegression()
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    rmse = mean_squared_error(y_test, y_pred, squared=False)
    return model, rmse

fill_model, fill_rmse = train_fill_predictor(hist_df)

# Extra feature: Recyclable classifier (simple synthetic)
@st.cache_data
def train_recycle_classifier(hist_df):
    # we will create a synthetic label: restaurants more likely to produce non-recyclable food waste, homes mixed
    df = hist_df.drop_duplicates(subset=['bin_id']).copy()
    df['is_restaurant'] = (df['type'] == 'Restaurant').astype(int)
    # synthetic label: recyclable if random influenced by type
    np.random.seed(0)
    df['recyclable'] = np.where(df['is_restaurant']==1, (np.random.rand(len(df)) < 0.3).astype(int),
                                (np.random.rand(len(df)) < 0.6).astype(int))
    X = df[['is_restaurant', 'busy_factor', 'capacity_kg']].values
    y = df['recyclable'].values
    clf = RandomForestClassifier(n_estimators=50, random_state=1)
    clf.fit(X, y)
    y_pred = clf.predict(X)
    acc = accuracy_score(y, y_pred)
    return clf, acc

recycle_clf, recycle_acc = train_recycle_classifier(hist_df)

# -------------------------
# Streamlit UI
# -------------------------
st.title("♻️ EcoTrash — Smart Waste Collection")
st.markdown("Route optimizer for garbage trucks that only visits bins predicted to be >80% full. "
            "ML predicts fill levels; a greedy TSP route visits the selected bins and estimates fuel & emissions.")

with st.sidebar:
    st.header("Truck & Simulation Inputs")
    truck_cap = st.number_input("Truck Capacity (kg)", min_value=200.0, value=2000.0, step=50.0)
    start_option = st.selectbox("Start Location", options=["Depot (City Center)", "Custom Lat/Lon"])
    if start_option == "Depot (City Center)":
        start_lat, start_lon = 12.9716, 77.5946
    else:
        start_lat = st.number_input("Start Latitude", value=float(12.9716))
        start_lon = st.number_input("Start Longitude", value=float(77.5946))
    day_of_week = st.selectbox("Day of week (for prediction)", options=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"], index= datetime.today().weekday() )
    day_map = {"Mon":0,"Tue":1,"Wed":2,"Thu":3,"Fri":4,"Sat":5,"Sun":6}
    dow = day_map[day_of_week]
    fuel_price = st.number_input("Fuel Price (USD per liter)", min_value=0.2, value=1.2, step=0.01)
    fuel_consumption = st.number_input("Truck Fuel Consumption (L / 100 km)", min_value=5.0, value=30.0, step=0.5)
    co2_per_liter = st.number_input("CO₂ per liter of diesel (kg)", min_value=2.3, value=2.68, step=0.01)

st.markdown("### Map of all bins (gray). Selected bins (>80% predicted fill) will appear in red/green.")
# show small map of bins
st.map(bins_df[['lat','lon']].rename(columns={'lat':'lat','lon':'lon'}))

# Predict fill for current day
def predict_fill_for_bins(bins_df, model, dow):
    df = bins_df.copy()
    df['is_restaurant'] = (df['type'] == 'Restaurant').astype(int)
    df['dow_sin'] = math.sin(2 * math.pi * dow / 7)
    df['dow_cos'] = math.cos(2 * math.pi * dow / 7)
    X = df[['is_restaurant','dow_sin','dow_cos','busy_factor','capacity_kg']].values
    preds = model.predict(X)
    df['pred_fill_kg'] = np.clip(preds, 0.0, df['capacity_kg'])
    df['pred_fill_frac'] = df['pred_fill_kg'] / df['capacity_kg']
    return df

pred_df = predict_fill_for_bins(bins_df, fill_model, dow)
st.sidebar.markdown(f"Fill model RMSE: **{fill_rmse:.2f} kg**  \nRecyclable classifier accuracy (synthetic): **{recycle_acc:.2f}**")

# filter bins predicted > 80% full (threshold)
threshold_frac = st.slider("Visit threshold (fraction full)", min_value=0.5, max_value=0.95, value=0.8, step=0.05)
candidate_bins = pred_df[pred_df['pred_fill_frac'] >= threshold_frac].copy()
st.markdown(f"**{len(candidate_bins)} bins** predicted >= {int(threshold_frac*100)}% full (truck cap {truck_cap} kg).")

# If truck capacity smaller than sum, planner should include up to capacity
total_pred_fill = candidate_bins['pred_fill_kg'].sum()
st.write(f"Total predicted fill of candidates: **{total_pred_fill:.1f} kg**")

# allow user to limit by capacity (pick top by predicted fill until capacity)
candidate_bins_sorted = candidate_bins.sort_values('pred_fill_frac', ascending=False).copy()
selected_bins = []
accum = 0.0
for _, r in candidate_bins_sorted.iterrows():
    if accum + r['pred_fill_kg'] <= truck_cap:
        selected_bins.append(r.to_dict())
        accum += r['pred_fill_kg']
    else:
        # partially include if desired? For simplicity skip partial loads in route selection
        continue

st.write(f"Selected bins to route (fitting into truck): **{len(selected_bins)}** - expected load: **{accum:.1f} kg**")

# optionally show top-N instead
top_n = st.number_input("Or override: select top N bins by fullness (0 = don't override)", min_value=0, value=0, step=1)
if top_n > 0:
    chosen = candidate_bins_sorted.head(int(top_n))
    selected_bins = [r.to_dict() for _, r in chosen.iterrows()]
    accum = sum(r['pred_fill_kg'] for r in selected_bins)
    st.write(f"Overrode selection: top {int(top_n)} bins chosen, expected load {accum:.1f} kg")

# Recyclable prediction on selected bins (extra feature)
def predict_recyclable(bin_rows, clf):
    X = np.array([[1 if r['type']=='Restaurant' else 0, r['busy_factor'], r['capacity_kg']] for r in bin_rows])
    preds = clf.predict(X)
    return preds

if selected_bins:
    recyclability = predict_recyclable(selected_bins, recycle_clf)
    for i, r in enumerate(selected_bins):
        r['recyclable_pred'] = bool(recyclability[i])

# Maintenance log (extra feature)
maintenance_bins = bins_df[bins_df['needs_maintenance']].copy()
st.sidebar.markdown("### Maintenance Log")
st.sidebar.write(f"{len(maintenance_bins)} bins flagged for maintenance (simulated).")
if not maintenance_bins.empty:
    st.sidebar.dataframe(maintenance_bins[['id','lat','lon','type']].head(6))

# Build route using greedy nearest neighbor
if selected_bins:
    start = (start_lat, start_lon)
    points = [{'id': r['id'], 'lat': r['lat'], 'lon': r['lon'], 'pred_fill_kg': r['pred_fill_kg'], 'type': r['type'], 'capacity_kg': r['capacity_kg'], 'recyclable_pred': r.get('recyclable_pred', False)} for r in selected_bins]
    route = nearest_neighbor_route(start, points)
    # compute distances
    total_dist = 0.0
    cur = {'lat': start[0], 'lon': start[1]}
    route_rows = []
    for idx, p in enumerate(route):
        d = haversine(cur['lat'], cur['lon'], p['lat'], p['lon'])
        total_dist += d
        route_rows.append({
            'order': idx+1,
            'bin_id': p['id'],
            'lat': p['lat'],
            'lon': p['lon'],
            'pred_fill_kg': round(p['pred_fill_kg'],2),
            'type': p['type'],
            'recyclable_pred': p['recyclable_pred'],
            'dist_from_prev_km': round(d,3)
        })
        cur = p
    # return to depot
    back_dist = haversine(cur['lat'], cur['lon'], start[0], start[1])
    total_dist += back_dist
    st.markdown("### Planned Route")
    st.write(f"Total route distance (round-trip): **{total_dist:.2f} km** (includes return to start) — visits **{len(route)}** bins")
    st.table(pd.DataFrame(route_rows))

    # Fuel & emissions estimates
    fuel_consumption_L_per_100km = fuel_consumption
    fuel_used = total_dist * fuel_consumption_L_per_100km / 100.0
    fuel_cost_total = fuel_used * fuel_price
    co2_total = fuel_used * co2_per_liter
    st.markdown("#### Fuel & Emissions Estimate")
    st.write(f"Estimated fuel used: **{fuel_used:.2f} L**, Fuel cost: **${fuel_cost_total:.2f}**, Estimated CO₂: **{co2_total:.2f} kg**")

    # Cost savings estimate: naive compare to visiting all bins (approx)
    # compute naive route distance = visiting all candidate bins (not only selected) via greedy from start
    all_candidate_points = [{'id': r['id'], 'lat': r['lat'], 'lon': r['lon']} for _, r in candidate_bins_sorted.iterrows()]
    naive_route = nearest_neighbor_route(start, all_candidate_points)
    # compute naive total distance
    cur = {'lat': start[0], 'lon': start[1]}
    naive_dist = 0.0
    for p in naive_route:
        naive_dist += haversine(cur['lat'], cur['lon'], p['lat'], p['lon'])
        cur = p
    naive_dist += haversine(cur['lat'], cur['lon'], start[0], start[1])
    st.write(f"Naive route visiting all predicted bins would be ~ **{naive_dist:.2f} km**")
    distance_saved = naive_dist - total_dist
    fuel_saved = distance_saved * fuel_consumption_L_per_100km / 100.0
    money_saved = fuel_saved * fuel_price
    st.success(f"Estimated distance saved: **{distance_saved:.2f} km**, fuel saved **{fuel_saved:.2f} L**, cost saved **${money_saved:.2f}**")

    # Show route map (use simple scatter via st.map)
    map_df = pd.DataFrame([{'lat': start[0], 'lon': start[1], 'label':'Start'}] + [{'lat': r['lat'], 'lon': r['lon'], 'label': r['id']} for r in route])
    st.map(map_df[['lat','lon']])

    # Export route CSV
    csv_buf = io.StringIO()
    pd.DataFrame(route_rows).to_csv(csv_buf, index=False)
    st.download_button("Download route CSV", data=csv_buf.getvalue(), file_name="ecotrash_route.csv", mime="text/csv")

else:
    st.info("No bins selected for routing (increase threshold or lower start location spread).")

# Summary & tips
st.markdown("---")
st.markdown("### Notes & how to use")
st.markdown("""
- The fill level model is a **linear regression baseline** trained on synthetic history. Replace with real data for production.
- The route planner uses **nearest-neighbor greedy TSP** (fast, easy). For optimal routes consider using OR-Tools or Concorde solver.
- Extra features included:
  1. Recyclable vs Non-recyclable classifier (synthetic).
  2. Fuel cost calculator & CO₂ estimator.
  3. Bin maintenance log.
  4. Dynamic scheduling (day-of-week effect).
  5. Cost savings estimate vs naively visiting all bins.
- To adapt to a city, provide real bin coordinates & historical fills; retrain the ML model and tune thresholds.
""")

st.markdown("Made with ♻️ — EcoTrash demo (synthetic data).")