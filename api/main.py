import duckdb

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.predict import load_model, predict_from_features, get_db_stats, FEATURE_COLS

import os
DB_PATH = Path(os.getenv('DB_PATH', 'data/processed/logs.duckdb'))

# State global de l'app (modèle + connexion db)
app_state = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Chargement du modèle et de la DB au démarrage, nettoyage à l'arrêt."""
    print("Chargement du modèle...")
    app_state['model'], app_state['scaler'] = load_model()
    print("Connexion DuckDB...")
    app_state['db'] = duckdb.connect(str(DB_PATH), read_only=True)
    print("API prête.")
    yield
    app_state['db'].close()


app = FastAPI(
    title="Log Anomaly Detection API",
    description="Détection d'anomalies sur logs HDFS avec Isolation Forest",
    version="1.0.0",
    lifespan=lifespan,
)


# --- Schémas Pydantic ---

class LogFeatures(BaseModel):
    total_events:       int   = Field(..., ge=1, example=20)
    count_info:         int   = Field(..., ge=0, example=18)
    count_warn:         int   = Field(..., ge=0, example=2)
    count_error:        int   = Field(..., ge=0, example=0)
    error_ratio:        float = Field(..., ge=0.0, le=1.0, example=0.1)
    unique_components:  int   = Field(..., ge=1, example=3)
    avg_message_length: float = Field(..., ge=0.0, example=90.5)
    std_message_length: float = Field(..., ge=0.0, example=12.3)
    session_duration:   int   = Field(..., ge=0, example=300)


class PredictionResponse(BaseModel):
    is_anomaly:    bool
    anomaly_score: float
    label:         str


# --- Endpoints ---

@app.get('/health', tags=['Monitoring'])
def health():
    """Healthcheck pour Kubernetes."""
    return {'status': 'ok', 'model_loaded': 'model' in app_state}


@app.get('/stats', tags=['Monitoring'])
def stats():
    """Statistiques live sur le dataset depuis DuckDB."""
    try:
        return get_db_stats(app_state['db'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post('/predict', response_model=PredictionResponse, tags=['Prediction'])
def predict(features: LogFeatures):
    """
    Prédit si une session de logs est anormale.
    Envoie les features d'une session, reçoit un score et un label.
    """
    if 'model' not in app_state:
        raise HTTPException(status_code=503, detail="Modèle non chargé")

    result = predict_from_features(
        features.model_dump(),
        app_state['model'],
        app_state['scaler'],
    )
    return result


@app.get('/', tags=['Info'])
def root():
    return {
        'project': 'Log Anomaly Detection',
        'docs':    '/docs',
        'health':  '/health',
        'stats':   '/stats',
    }
