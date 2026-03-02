import duckdb
import pandas as pd
from pathlib import Path
from src.parser import parse_log_file


def create_database(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Crée ou ouvre la base DuckDB."""
    conn = duckdb.connect(str(db_path))
    print("creation de la base sur DuckDB done")
    return conn


def ingest_logs(conn: duckdb.DuckDBPyConnection, log_path: Path) -> None:
    """Ingère les logs par chunks pour éviter les problèmes mémoire RAM."""
    from src.parser import parse_log_file_chunked

    conn.execute("DROP TABLE IF EXISTS raw_logs")

    # Création de la table sur le premier chunk
    first_chunk = True
    total = 0

    for chunk_df in parse_log_file_chunked(log_path, chunk_size=50_000):
        if first_chunk:
            conn.execute("""
                CREATE TABLE raw_logs AS
                SELECT * FROM chunk_df
            """)
            first_chunk = False
        else:
            conn.execute("""
                INSERT INTO raw_logs
                SELECT * FROM chunk_df
            """)
        total += len(chunk_df)
        print(f"  {total:,} lignes ingérées...", end='\r')

    print(f"\n  Total : {total:,} lignes ingérées dans DuckDB (table raw_logs)")


def ingest_labels(conn: duckdb.DuckDBPyConnection, labels_path: Path) -> None:
    """Ingère les labels dans DuckDB — utilisés uniquement pour l'évaluation."""
    labels_df = pd.read_csv(labels_path)
    # Normalisation du nom de colonne selon le fichier
    labels_df.columns = [c.strip() for c in labels_df.columns]
    conn.execute("DROP TABLE IF EXISTS labels")
    conn.execute("""
        CREATE TABLE labels AS
        SELECT * FROM labels_df
    """)
    count = conn.execute("SELECT COUNT(*) FROM labels").fetchone()[0]
    print(f"  {count:,} labels ingérés dans DuckDB (table labels)")


def build_features(conn: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """
    Feature engineering par session (block_id) en SQL pur via DuckDB.
    Chaque ligne du résultat = une session = un block_id.
    """
    query = """
        SELECT
            block_id,

            -- Volume d'activité
            COUNT(*)                                        AS total_events,

            -- Distribution des niveaux de log
            SUM(CASE WHEN level = 'INFO'  THEN 1 ELSE 0 END)  AS count_info,
            SUM(CASE WHEN level = 'WARN'  THEN 1 ELSE 0 END)  AS count_warn,
            SUM(CASE WHEN level = 'ERROR' THEN 1 ELSE 0 END)  AS count_error,

            -- Ratio warn+error sur total (signal fort d'anomalie)
            ROUND(
                (SUM(CASE WHEN level IN ('WARN','ERROR') THEN 1 ELSE 0 END)
                * 1.0 / COUNT(*)), 4
            )                                                   AS error_ratio,

            -- Diversité des composants impliqués
            COUNT(DISTINCT component)                           AS unique_components,

            -- Diversité des events (basé sur longueur moyenne des messages)
            ROUND(AVG(LENGTH(message)), 2)                      AS avg_message_length,
            ROUND(STDDEV(LENGTH(message)), 2)                   AS std_message_length,

            -- Durée de la session (en secondes, basé sur heure HHMMSS)
            MAX(CAST(time AS INTEGER)) - MIN(CAST(time AS INTEGER)) AS session_duration

        FROM raw_logs
        WHERE block_id IS NOT NULL
        GROUP BY block_id
        HAVING COUNT(*) >= 3
    """

    df_features = conn.execute(query).df()
    print(f"  {len(df_features):,} sessions extraites avec features")
    return df_features


def save_features(conn: duckdb.DuckDBPyConnection, df_features: pd.DataFrame) -> None:
    """Sauvegarde les features dans DuckDB ET en CSV pour traçabilité."""
    conn.execute("DROP TABLE IF EXISTS features")
    conn.execute("""
        CREATE TABLE features AS
        SELECT * FROM df_features
    """)
    df_features.to_csv('data/processed/features.csv', index=False)
    print(f"  Features sauvegardées (table DuckDB + data/processed/features.csv)")


def run_exploration(conn: duckdb.DuckDBPyConnection) -> None:
    """
    Quelques requêtes analytiques pour l'EDA.
    Ce genre de chose sera dans le notebook aussi.
    """
    print("\n--- Exploration DuckDB ---")

    print("\nDistribution des niveaux de log :")
    print(conn.execute("""
        SELECT level, COUNT(*) as count,
               ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) as pct
        FROM raw_logs
        GROUP BY level
        ORDER BY count DESC
    """).df().to_string(index=False))

    print("\nTop 10 composants les plus actifs :")
    print(conn.execute("""
        SELECT component, COUNT(*) as count
        FROM raw_logs
        GROUP BY component
        ORDER BY count DESC
        LIMIT 10
    """).df().to_string(index=False))

    print("\nSessions avec le plus d'erreurs :")
    print(conn.execute("""
        SELECT block_id, count_error, total_events, error_ratio
        FROM features
        ORDER BY count_error DESC
        LIMIT 5
    """).df().to_string(index=False))


if __name__ == '__main__':
    from pathlib import Path

    DB_PATH        = Path('data/processed/logs.duckdb')
    LOG_PATH       = Path('data/raw/HDFS.log')
    LABELS_PATH    = Path('data/raw/preprocessed/anomaly_label.csv')

    # Parse not by chunks, create memory problem
    #df_raw = parse_log_file(LOG_PATH, max_lines=100_000) # remove max_lines=100_000 at the end of tests

    # DuckDB — parsing et ingestion par chunks
    conn = create_database(DB_PATH)
    ingest_logs(conn, LOG_PATH)
    ingest_labels(conn, LABELS_PATH)
    print("Ingestion in database done")

    # Features
    df_features = build_features(conn)
    save_features(conn, df_features)
    print("featuring done")

    # Exploration
    run_exploration(conn)

    conn.close()
    
