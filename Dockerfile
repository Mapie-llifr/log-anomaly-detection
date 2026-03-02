# --- Stage 1 : builder ---
FROM python:3.11-slim AS builder

WORKDIR /app

# Dépendances système minimales
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --prefix=/install --no-cache-dir -r requirements.txt


# --- Stage 2 : runtime ---
FROM python:3.11-slim AS runtime

WORKDIR /app

# Copie des packages installés depuis le builder
COPY --from=builder /install /usr/local

# Copie du code source
COPY src/     ./src/
COPY api/     ./api/
COPY models/  ./models/

# La base DuckDB et les données sont montées en volume
# On ne les embarque pas dans l'image

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
