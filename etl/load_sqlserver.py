"""Backward-compatible entry point for the SQL Server-only ETL pipeline."""
import json

try:
    from .run_etl import run
except ImportError:
    from run_etl import run

if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
