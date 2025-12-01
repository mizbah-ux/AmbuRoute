import pandas as pd
import numpy as np
import joblib
import os
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error

HERE = os.path.dirname(__file__)
DATA_CSV = os.path.join(HERE, '..', '..', 'data', 'traffic_history.csv')
OUT_MODEL = os.path.join(HERE, '..', 'model', 'model.pkl')
os.makedirs(os.path.dirname(OUT_MODEL), exist_ok=True)

def prepare_features(df):
    # create hour/day features
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['timestamp'].dt.hour
    df['day'] = df['timestamp'].dt.dayofweek
    # use dummies for weather
    X = pd.get_dummies(df[['hour','day','weather','incident_flag']].astype({'hour':'int','day':'int','incident_flag':'int'}))
    X['temp'] = df['temp']
    # include segment_id as a categorical feature (one-hot)
    X = pd.concat([X, pd.get_dummies(df['segment_id'], prefix='seg')], axis=1)
    return X

def train():
    print("Loading data from", DATA_CSV)
    df = pd.read_csv(DATA_CSV)
    X = prepare_features(df)
    y = df['traffic_density']
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, random_state=42, shuffle=True)
    model = RandomForestRegressor(n_estimators=100, n_jobs=-1, random_state=42)
    model.fit(X_train, y_train)
    preds = model.predict(X_val)
    mae = mean_absolute_error(y_val, preds)
    print("Validation MAE:", mae)
    # Save model and feature columns order for consistent inference
    joblib.dump({'model': model, 'feature_columns': X.columns.tolist()}, OUT_MODEL)
    print("Saved model to", OUT_MODEL)

if __name__ == '__main__':
    train()
