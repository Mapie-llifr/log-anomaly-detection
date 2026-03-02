import joblib
import duckdb
import pandas as pd
import numpy as np

from pathlib import Path
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

import os

DB_PATH     = Path(os.getenv('DB_PATH', 'data/processed/logs.duckdb'))
MODEL_PATH  = Path(os.getenv('MODEL_PATH', 'models/isolation_forest.joblib'))
SCALER_PATH = Path(os.getenv('SCALER_PATH', 'models/scaler.joblib'))

FEATURE_COLS = [
    'total_events',
    'count_info',
    'count_warn',
    'count_error',
    'error_ratio',
    'unique_components',
    'avg_message_length',
    'std_message_length',
    'session_duration',
]


def load_model() -> tuple[IsolationForest, StandardScaler]:
    model  = joblib.load(MODEL_PATH)
    scaler = joblib.load(SCALER_PATH)
    return model, scaler


def predict_from_features(features: dict, model: IsolationForest, scaler: StandardScaler) -> dict:
    """
    Prend un dict de features, retourne le score d'anomalie et la prédiction.
    """
    df = pd.DataFrame([features])[FEATURE_COLS]
    df['std_message_length'] = df['std_message_length'].fillna(0.0)

    X_scaled = scaler.transform(df)
    raw_pred    = model.predict(X_scaled)[0]
    anomaly_score = float(-model.score_samples(X_scaled)[0])

    return {
        'is_anomaly': bool(raw_pred == -1),
        'anomaly_score': round(anomaly_score, 6),
        'label': 'Anomaly' if raw_pred == -1 else 'Normal',
    }


def get_db_stats(conn: duckdb.DuckDBPyConnection) -> dict:
    """Stats live depuis DuckDB pour l'endpoint /stats."""
    stats = conn.execute("""
        SELECT
            COUNT(*)                                                AS total_sessions,
            ROUND(AVG(total_events), 2)                            AS avg_events_per_session,
            ROUND(AVG(error_ratio), 4)                             AS avg_error_ratio,
            SUM(CASE WHEN count_warn > 0 THEN 1 ELSE 0 END)        AS sessions_with_warnings,
            MAX(total_events)                                       AS max_events_in_session
        FROM features
    """).fetchone()

    return {
        'total_sessions':         stats[0],
        'avg_events_per_session': stats[1],
        'avg_error_ratio':        stats[2],
        'sessions_with_warnings': stats[3],
        'max_events_in_session':  stats[4],
    }
