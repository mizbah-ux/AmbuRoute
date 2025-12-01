import pandas as pd
import numpy as np
import random
from datetime import datetime, timedelta
import os

OUT_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data')
os.makedirs(OUT_PATH, exist_ok=True)
OUT_FILE = os.path.join(OUT_PATH, 'traffic_history.csv')

def gen(n_segments=7, days=14):
    rows=[]
    start = datetime.now() - timedelta(days=days)
    # segment ids from sample_graph edges
    segs = ['seg_AB','seg_AC','seg_BF','seg_CD','seg_CE','seg_DE','seg_EF']
    for seg in segs:
        for d in range(days*24):
            ts = start + timedelta(hours=d)
            hour = ts.hour
            # rush hours produce higher base
            base = 20 + (45 if hour in [8,9,17,18] else 0)
            noise = random.uniform(-8,8)
            weather_bad = random.random() < 0.12
            incident = 1 if random.random() < 0.03 else 0
            density = max(0,min(100, base + noise + (25 if weather_bad else 0) + (30 if incident else 0)))
            rows.append({
                'segment_id': seg,
                'timestamp': ts.isoformat(),
                'traffic_density': density,
                'temp': round(random.uniform(20,35),1),
                'weather': 'rain' if weather_bad else 'clear',
                'incident_flag': incident
            })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_FILE, index=False)
    print("Generated", len(df), "rows at", OUT_FILE)

if __name__ == '__main__':
    gen()
