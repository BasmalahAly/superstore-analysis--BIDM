"""Load the checked-in T-SQL warehouse script without SSMS or sqlcmd."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pyodbc


ROOT = Path(__file__).resolve().parents[1]
IMPORT_FILE = ROOT / "database" / "superstore_dw_import.sql"
DATABASE = "superstore_dw"


def get_driver() -> str:
    installed = pyodbc.drivers()
    requested = os.getenv("SQLSERVER_DRIVER")
    if requested:
        if requested not in installed:
            raise RuntimeError(f"ODBC driver {requested!r} is not installed. Available drivers: {installed}")
        return requested
    for name in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server"):
        if name in installed:
            return name
    raise RuntimeError("No SQL Server ODBC driver is installed.")


def connection_string(server: str, database: str, driver: str) -> str:
    value = f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes;"
    if driver in {"ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"}:
        value += "Encrypt=yes;TrustServerCertificate=yes;"
    return value


def batches(sql: str) -> list[str]:
    return [batch.strip() for batch in re.split(r"(?im)^\s*GO\s*(?:--.*)?$", sql) if batch.strip()]


def run() -> int:
    server = os.getenv("SQLSERVER_SERVER", r"localhost\SQLEXPRESS")
    driver = get_driver()
    script = IMPORT_FILE.read_text(encoding="utf-8-sig")
    sql_batches = batches(script)

    with pyodbc.connect(connection_string(server, "master", driver), timeout=8, autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT DB_ID(?)", DATABASE)
        already_exists = cursor.fetchone()[0] is not None
        if already_exists:
            print(f"WARNING: {DATABASE} already exists. The import script drops and rebuilds its project tables.")
            if input("Type REBUILD to continue: ").strip() != "REBUILD":
                print("Stopped. No SQL changes were made.")
                return 1

        print(f"Loading {DATABASE} on {server} using ODBC driver {driver} ({len(sql_batches)} batches).")
        for number, batch in enumerate(sql_batches, start=1):
            try:
                cursor.execute(batch)
                while cursor.nextset():
                    pass
            except pyodbc.Error as exc:
                raise RuntimeError(f"Import failed in SQL batch {number}/{len(sql_batches)}: {exc}") from exc
            if number % 25 == 0 or number == len(sql_batches):
                print(f"Completed {number}/{len(sql_batches)} batches.")

    with pyodbc.connect(connection_string(server, DATABASE, driver), timeout=8) as conn:
        cursor = conn.cursor()
        sales_count = cursor.execute("SELECT COUNT_BIG(*) FROM dbo.fact_sales").fetchone()[0]
        returns_count = cursor.execute("SELECT COUNT_BIG(*) FROM dbo.fact_returns").fetchone()[0]
    print(f"Warehouse ready: {sales_count:,} sales rows, {returns_count:,} returned orders.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except Exception as exc:
        print(f"Warehouse load failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
