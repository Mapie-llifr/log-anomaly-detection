# Log Anomaly Detection Pipeline

Détection d'anomalies sur des logs système HDFS avec une stack ML moderne.
Projet réalisé pour améliorer mes compétences en Data Science, Data Engineering et MLOps.

## Stack technique

| Outil | Rôle |
|-------|------|
| **DuckDB** | Stockage et feature engineering analytique |
| **Isolation Forest** | Détection d'anomalies non supervisée |
| **SHAP** | Explicabilité du modèle |
| **FastAPI** | Serving du modèle |
| **Docker** | Containerisation |
| **Kubernetes (Kind)** | Orchestration locale |
| **Terraform** | Infrastructure as Code |

## Architecture
```
logs bruts (HDFS.log)
        ↓
parsing & feature engineering (Python + DuckDB)
        ↓
Isolation Forest (scikit-learn, non supervisé)
        ↓
FastAPI /predict /health /stats
        ↓
Docker image
        ↓
Kubernetes (Kind) ← piloté par Terraform
```

## Approche méthodologique

Le modèle est entraîné de manière **non supervisée** (sans labels).
Les labels du dataset HDFS sont utilisés **uniquement pour l'évaluation**,
ce qui reproduit fidèlement les conditions réelles de production où
la vérité terrain n'est pas disponible à l'entraînement.

**Résultats obtenus :**
- ROC-AUC : 0.9559
- PR-AUC : 0.3289 (2.4% d'anomalies dans le dataset, problème très déséquilibré)

## Dataset

**HDFS Log Dataset** — Loghub, open source, disponible sur Zenodo.

- 11,175,629 lignes de logs
- 572,111 sessions (block_id)
- 13,888 anomalies réelles (2.4%)

Téléchargement :
```bash
cd data/raw
wget https://zenodo.org/record/8196385/files/HDFS_v1.zip
unzip HDFS_v1.zip
```

Les fichiers attendus :
- `data/raw/HDFS.log` — logs bruts
- `data/raw/preprocessed/anomaly_label.csv` — labels (évaluation uniquement)

## Installation

### Prérequis

- Python 3.10+
- Docker
- kubectl
- Kind
- Terraform

### Environnement Python
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Utilisation

### 1. Feature engineering et ingestion DuckDB
```bash
python -m src.features
```

Crée la base DuckDB dans `data/processed/logs.duckdb` et extrait les features par session.

### 2. Entraînement du modèle
```bash
python -m src.train
```

Entraîne l'Isolation Forest, évalue avec les labels, génère les graphiques SHAP.
Les artefacts sont sauvegardés dans `models/`.

### 3. Lancer l'API en local
```bash
uvicorn api.main:app --reload
```

Documentation interactive disponible sur `http://localhost:8000/docs`.

**Endpoints :**

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/predict` | POST | Prédit si une session est anormale |
| `/health` | GET | Healthcheck pour Kubernetes |
| `/stats` | GET | Statistiques live depuis DuckDB |

**Exemple de requête :**
```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{
    "total_events": 20,
    "count_info": 20,
    "count_warn": 0,
    "count_error": 0,
    "error_ratio": 0.0,
    "unique_components": 3,
    "avg_message_length": 90.5,
    "std_message_length": 12.3,
    "session_duration": 300
  }'
```

### 4. Déploiement Kubernetes avec Terraform

#### Prérequis au déploiement

**a) Créer le cluster Kind**
```bash
kind create cluster --name anomaly-detection
```

**b) Charger l'image Docker dans Kind**

Cette étape est manuelle car Kind utilise un registry isolé de Docker.
En production, l'image serait poussée sur un registry distant (Docker Hub, AWS ECR, etc.)
et Kubernetes irait la télécharger directement.
```bash
docker build -t log-anomaly-detection:latest .
kind load docker-image log-anomaly-detection:latest --name anomaly-detection
```

**c) Créer le lien symbolique pour le volume DuckDB**

Kubernetes ne supporte pas les chemins avec espaces dans les host_path.
On crée un lien symbolique sans espaces vers le dossier de données :
```bash
sudo mkdir -p /data/anomaly
sudo ln -s "/chemin/absolu/vers/log-anomaly-detection/data/processed" /data/anomaly/processed
```

#### Déploiement
```bash
cd terraform
terraform init
terraform plan   # dry-run, vérifie ce qui va être créé
terraform apply  # déploie namespace, deployment et service
```

Vérifie que les pods tournent :
```bash
kubectl get pods -n anomaly-detection
kubectl get services -n anomaly-detection
```

#### Accéder à l'API dans le cluster
```bash
kubectl port-forward service/anomaly-api-service 8080:80 -n anomaly-detection
```

L'API est accessible sur `http://localhost:8080`.

#### Supprimer le déploiement
```bash
terraform destroy
```

## Structure du projet
```
log-anomaly-detection/
├── data/
│   ├── raw/              # logs bruts (non versionnés)
│   └── processed/        # features extraites + base DuckDB
├── notebooks/
│   └── exploration.ipynb
├── src/
│   ├── parser.py         # parsing des logs bruts
│   ├── features.py       # feature engineering via DuckDB
│   ├── train.py          # entraînement + évaluation + SHAP
│   └── predict.py        # logique de prédiction
├── api/
│   └── main.py           # FastAPI
├── terraform/
│   └── main.tf           # infrastructure as code
├── models/               # modèle sérialisé (non versionné)
├── Dockerfile
└── requirements.txt
```

## Notes sur le déploiement local vs production

| Aspect | Local (ce projet) | Production |
|--------|------------------|------------|
| Registry image | `kind load` manuel | Docker Hub / ECR |
| Volume DuckDB | `host_path` + symlink | PersistentVolumeClaim |
| Exposition API | `kubectl port-forward` | LoadBalancer / Ingress |
| Replicas | 2 | Autoscaling |
| Secrets | Variables d'env | Kubernetes Secrets / Vault |
