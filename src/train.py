import joblib
import shap
import duckdb
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from pathlib import Path
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    classification_report,
    precision_recall_curve,
    roc_auc_score,
    average_precision_score,
)

DB_PATH    = Path('data/processed/logs.duckdb')
MODEL_PATH = Path('models/isolation_forest.joblib')
SCALER_PATH = Path('models/scaler.joblib')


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


def load_data(conn: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.Series]:
    """
    Charge les features et les labels depuis DuckDB.
    Les labels ne servent qu'à l'évaluation, pas à l'entraînement.
    """
    df = conn.execute("""
        SELECT
            f.*,
            CASE WHEN l.label = 'Anomaly' THEN 1 ELSE 0 END AS is_anomaly
        FROM features f
        LEFT JOIN labels l ON f.block_id = l.BlockId
    """).df()

    # On remplace les NaN de std_message_length (sessions à 1 event)
    df['std_message_length'] = df['std_message_length'].fillna(0.0)

    X = df[FEATURE_COLS]
    y = df['is_anomaly']

    print(f"  Dataset : {len(df):,} sessions")
    print(f"  Anomalies réelles : {y.sum():,} ({y.mean()*100:.1f}%)")

    return X, y


def train_model(X: pd.DataFrame) -> tuple[IsolationForest, StandardScaler]:
    """
    Entraînement non supervisé — y n'est pas utilisé ici.
    contamination='auto' laisse le modèle estimer le taux d'anomalies.
    """
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = IsolationForest(
        n_estimators=200,
        contamination='auto',
        max_samples='auto',
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_scaled)

    print("  Modèle entraîné")
    return model, scaler


def evaluate(
    model: IsolationForest,
    scaler: StandardScaler,
    X: pd.DataFrame,
    y: pd.Series,
) -> None:
    """
    Évaluation avec les labels — uniquement pour mesurer la qualité.
    Isolation Forest retourne -1 (anomalie) ou 1 (normal).
    On convertit en 0/1 pour comparer avec y.
    """
    X_scaled = scaler.transform(X)

    # Prédictions binaires : -1 → 1 (anomalie), 1 → 0 (normal)
    raw_preds = model.predict(X_scaled)
    y_pred = (raw_preds == -1).astype(int)

    # Score d'anomalie continu (plus c'est bas, plus c'est anormal)
    scores = model.score_samples(X_scaled)
    # On inverse pour avoir un score "probabilité d'anomalie"
    anomaly_scores = -scores

    print("\n--- Évaluation (labels utilisés uniquement ici) ---")
    print(classification_report(y, y_pred, target_names=['Normal', 'Anomalie']))

    pr_auc = average_precision_score(y, anomaly_scores)
    try:
        roc_auc = roc_auc_score(y, anomaly_scores)
        print(f"  ROC-AUC  : {roc_auc:.4f}")
    except ValueError:
        pass
    print(f"  PR-AUC   : {pr_auc:.4f}")

    # Courbe Precision-Recall
    precision, recall, _ = precision_recall_curve(y, anomaly_scores)
    plt.figure(figsize=(8, 5))
    plt.plot(recall, precision, marker='.', label=f'PR-AUC = {pr_auc:.4f}')
    plt.xlabel('Recall')
    plt.ylabel('Precision')
    plt.title('Precision-Recall Curve — Isolation Forest')
    plt.legend()
    plt.tight_layout()
    plt.savefig('models/pr_curve.png', dpi=150)
    print("  Courbe PR sauvegardée dans models/pr_curve.png")


def explain(
    model: IsolationForest,
    scaler: StandardScaler,
    X: pd.DataFrame,
) -> None:
    """
    Explicabilité avec SHAP.
    On prend un échantillon pour que ce soit rapide.
    """
    print("\n--- SHAP feature importance ---")
    X_scaled = scaler.transform(X)
    X_scaled_df = pd.DataFrame(X_scaled, columns=FEATURE_COLS)

    sample = X_scaled_df.sample(n=min(2000, len(X_scaled_df)), random_state=42)

    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(sample)

    plt.figure()
    shap.summary_plot(
        shap_values,
        sample,
        feature_names=FEATURE_COLS,
        show=False,
        plot_type='bar',
    )
    plt.tight_layout()
    plt.savefig('models/shap_importance.png', dpi=150)
    print("  SHAP importance sauvegardée dans models/shap_importance.png")


def save_artifacts(model: IsolationForest, scaler: StandardScaler) -> None:
    joblib.dump(model, MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)
    print(f"\n  Modèle sauvegardé : {MODEL_PATH}")
    print(f"  Scaler sauvegardé : {SCALER_PATH}")


if __name__ == '__main__':
    conn = duckdb.connect(str(DB_PATH))

    print("Chargement des données...")
    X, y = load_data(conn)

    print("\nEntraînement...")
    model, scaler = train_model(X)

    evaluate(model, scaler, X, y)
    explain(model, scaler, X)
    save_artifacts(model, scaler)

    conn.close()
    print("\nÉtape 3 terminée.")
