# Log Anomaly Detection Pipeline

Détection d'anomalies sur des logs système HDFS avec une stack ML moderne.

## Stack
- **DuckDB** — stockage et feature engineering analytique
- **Isolation Forest** — détection d'anomalies non supervisée
- **SHAP** — explicabilité du modèle
- **FastAPI** — serving du modèle
- **Docker** — containerisation
- **Kubernetes (Kind)** — orchestration locale
- **Terraform** — infrastructure as code

## Approche méthodologique
Le modèle est entraîné de manière **non supervisée** (sans labels).
Les labels du dataset HDFS sont utilisés **uniquement pour l'évaluation**,
ce qui reproduit fidèlement les conditions réelles de production.

## Setup
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
