import re
import pandas as pd
from pathlib import Path

# Regex pour parser une ligne de log HDFS
LOG_PATTERN = re.compile(
    r'(?P<date>\d{6})\s+'
    r'(?P<time>\d{6})\s+'
    r'(?P<pid>\d+)\s+'
    r'(?P<level>\w+)\s+'
    r'(?P<component>[\w.$]+):\s+'
    r'(?P<message>.+)'
)

# Regex pour extraire le block ID (identifiant de session)
BLOCK_PATTERN = re.compile(r'(blk_-?\d+)')


def parse_line(line: str) -> dict | None:
    """Parse une ligne de log, retourne None si la ligne ne matche pas."""
    match = LOG_PATTERN.match(line.strip())
    if not match:
        return None

    data = match.groupdict()

    # Extraction du block ID
    block_match = BLOCK_PATTERN.search(data['message'])
    data['block_id'] = block_match.group(1) if block_match is not None else None

    return data


def parse_log_file(log_path: Path, max_lines: int = None) -> pd.DataFrame:
    """
    Parse le fichier de logs complet.
    max_lines permet de limiter pour les tests.
    """
    records = []
    errors = 0

    print(f"Parsing {log_path}...")

    with open(log_path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if max_lines is not None and i >= max_lines:
                break

            parsed = parse_line(line)
            if parsed:
                records.append(parsed)
            else:
                errors += 1

    print(f"  {len(records):,} lignes parsées, {errors:,} erreurs ignorées")

    df = pd.DataFrame(records)

    # Typage propre
    df['level'] = df['level'].astype('category')
    df['component'] = df['component'].astype('category')

    return df

def parse_log_file_chunked(log_path: Path, chunk_size: int = 100_000):
    """Générateur qui yielde des chunks de DataFrame pour limiter l'usage RAM."""
    records = []

    with open(log_path, 'r', encoding='utf-8') as f:
        for line in f:
            parsed = parse_line(line)
            if parsed is not None:
                records.append(parsed)

            if len(records) >= chunk_size:
                yield pd.DataFrame(records)
                records = []

    if len(records) > 0:
        yield pd.DataFrame(records)

if __name__ == '__main__':
    log_path = Path('data/raw/HDFS.log')
    df = parse_log_file(log_path, max_lines=100_000)
    print(df.head())
    print(df.dtypes)
    print(f"Niveaux de log : {df['level'].unique().tolist()}")
    print(f"Block IDs uniques : {df['block_id'].nunique():,}")
