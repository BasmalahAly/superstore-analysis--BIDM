"""Export a read-only dashboard dataset from the local SQL Server warehouse to SQLite."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pandas as pd
import pyodbc


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "deploy" / "superstore_dashboard.sqlite"
QUERY = """
SELECT f.order_id, od.full_date AS order_date, c.customer_id, c.segment,
       p.product_id, p.product_name, p.category, p.sub_category,
       r.region_name, g.state, g.city, sm.ship_mode, op.priority_name,
       f.sales, f.quantity, f.discount, f.profit, f.shipping_cost,
       CASE WHEN ret.order_id IS NULL THEN 0 ELSE 1 END AS is_returned,
       rr.region_name AS return_region_name
FROM dbo.fact_sales f
JOIN dbo.dim_date od ON od.date_key=f.order_date_key
JOIN dbo.dim_customer c ON c.customer_key=f.customer_key
JOIN dbo.dim_product p ON p.product_key=f.product_key
JOIN dbo.dim_region r ON r.region_key=f.region_key
JOIN dbo.dim_geography g ON g.geography_key=f.geography_key
JOIN dbo.dim_ship_mode sm ON sm.ship_mode_key=f.ship_mode_key
JOIN dbo.dim_order_priority op ON op.priority_key=f.priority_key
LEFT JOIN dbo.fact_returns ret ON ret.order_id=f.order_id
LEFT JOIN dbo.dim_region rr ON rr.region_key=ret.region_key;
"""


def main() -> None:
    drivers = pyodbc.drivers()
    driver = os.getenv("SQLSERVER_DRIVER") or next(
        (name for name in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server") if name in drivers),
        None,
    )
    if not driver:
        raise SystemExit("No SQL Server ODBC driver found. Install one, then rerun this command.")
    server = os.getenv("SQLSERVER_SERVER", r"localhost\SQLEXPRESS")
    database = os.getenv("SQLSERVER_DATABASE", "superstore_dw")
    connection = f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes;"
    if driver in {"ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"}:
        connection += "Encrypt=yes;TrustServerCertificate=yes;"

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with pyodbc.connect(connection, timeout=15) as sql_conn:
        data = pd.read_sql_query(QUERY, sql_conn)
    if data.empty:
        raise SystemExit("The warehouse query returned no rows; no snapshot was written.")
    with sqlite3.connect(OUTPUT) as sqlite_conn:
        data.to_sql("dashboard_sales", sqlite_conn, if_exists="replace", index=False)
        sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_dashboard_sales_order_date ON dashboard_sales(order_date)")
    print(f"Exported {len(data):,} warehouse rows to {OUTPUT}")
    print("This SQLite database is a deployment copy of the SQL Server warehouse query.")


if __name__ == "__main__":
    main()
