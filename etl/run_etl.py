"""Extract, transform, and load the Superstore warehouse into SQL Server."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal

import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source" / "Sample_Superstore_USA_original.xls"
CLEAN_DIR = ROOT / "data" / "processed"
SCHEMA = ROOT / "sql" / "schema.sql"
IMPORT_SQL = ROOT / "database" / "superstore_dw_import.sql"
DB_NAME = "superstore_dw"
SERVER = os.getenv("SQLSERVER_SERVER", "localhost")
SQLCMD = os.getenv("SQLCMD", "sqlcmd")
CALENDAR_START = pd.Timestamp("2012-01-01")
CALENDAR_END = pd.Timestamp("2016-12-31")
RENAME = {
    "Row ID":"source_row_id", "Order ID":"order_id", "Order Date":"order_date", "Ship Date":"ship_date",
    "Ship Mode":"ship_mode", "Customer ID":"customer_id", "Customer Name":"customer_name", "Segment":"segment",
    "Postal Code":"postal_code", "City":"city", "State":"state", "Country":"country", "Region":"region",
    "Market":"market", "Product ID":"product_id", "Category":"category", "Sub-Category":"sub_category",
    "Product Name":"product_name", "Sales":"sales", "Quantity":"quantity", "Discount":"discount",
    "Profit":"profit", "Shipping Cost":"shipping_cost", "Order Priority":"order_priority",
}
TABLES = ["dim_date","dim_customer","dim_product","dim_region","dim_geography",
          "dim_ship_mode","dim_order_priority","fact_sales","fact_returns"]


def normalize_text(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().replace("", pd.NA)


def _sql_literal(value) -> str:
    if value is None or pd.isna(value):
        return "NULL"
    if isinstance(value, (bool, np.bool_)):
        return "1" if value else "0"
    if isinstance(value, (int, np.integer)):
        return str(value)
    if isinstance(value, (float, np.floating, Decimal)):
        return format(float(value), ".15g")
    if isinstance(value, (pd.Timestamp, datetime)):
        return "CONVERT(date, N'" + value.strftime("%Y-%m-%d") + "', 23)"
    if isinstance(value, date):
        return "CONVERT(date, N'" + value.isoformat() + "', 23)"
    return "N'" + str(value).replace("'", "''") + "'"


def _insert_statements(table: str, columns: list[str], rows: list[tuple], batch_size: int = 300) -> list[str]:
    column_sql = ", ".join(f"[{column}]" for column in columns)
    statements = []
    for start in range(0, len(rows), batch_size):
        values = ",\n".join(
            "(" + ", ".join(_sql_literal(value) for value in row) + ")"
            for row in rows[start:start + batch_size]
        )
        statements.append(f"INSERT INTO dbo.[{table}] ({column_sql}) VALUES\n{values};\nGO")
    return statements


def extract() -> dict:
    """Extract the three source sheets without modifying the original workbook."""
    if not SOURCE.exists():
        raise FileNotFoundError(f"Source workbook not found: {SOURCE}")
    try:
        workbook = pd.ExcelFile(SOURCE, engine="calamine")
        return {
            "orders_raw": pd.read_excel(workbook, sheet_name="Orders"),
            "returns_raw": pd.read_excel(workbook, sheet_name="Returns"),
            "people_raw": pd.read_excel(workbook, sheet_name="People"),
        }
    except ImportError as exc:
        raise RuntimeError("Install dependencies with: python -m pip install -r requirements.txt") from exc


def transform(source: dict) -> dict:
    """Clean the source sheets and prepare the flat extract, dimensions, and facts."""
    orders_raw = source["orders_raw"]
    returns_raw = source["returns_raw"]
    people_raw = source["people_raw"]
    missing_cols = set(RENAME) - set(orders_raw.columns)
    if missing_cols:
        raise ValueError(f"Orders sheet missing expected columns: {sorted(missing_cols)}")

    exact_duplicates = int(orders_raw.duplicated().sum())
    orders = orders_raw.drop_duplicates().copy().rename(columns=RENAME)
    if orders[orders.duplicated(subset=["source_row_id"], keep=False)].shape[0]:
        raise ValueError("Conflicting duplicate Row ID values found; resolve before loading.")
    source_nulls = {str(k):int(v) for k,v in orders_raw.isna().sum().items()}
    text_cols = ["order_id","ship_mode","customer_id","customer_name","segment","city","state","country",
                 "region","market","product_id","category","sub_category","product_name","order_priority"]
    for col in text_cols:
        orders[col] = normalize_text(orders[col])
        if orders[col].isna().any():
            raise ValueError(f"Missing required text in {col}; review source quality.")

    # Project rule: Customer ID and Customer Base ID are the same identifier.
    orders["customer_base_id"] = orders.customer_id

    orders["order_date"] = pd.to_datetime(orders.order_date, errors="coerce")
    orders["ship_date"] = pd.to_datetime(orders.ship_date, errors="coerce")
    for col in ["source_row_id","quantity","sales","discount","profit","shipping_cost"]:
        orders[col] = pd.to_numeric(orders[col], errors="coerce")
    numeric_date = ["order_date","ship_date","source_row_id","quantity","sales","discount","profit","shipping_cost"]
    if orders[numeric_date].isna().any().any():
        raise ValueError("Missing or invalid required date/numeric value; review the original workbook.")
    if (orders.ship_date < orders.order_date).any() or (orders.quantity <= 0).any() or (orders.sales < 0).any():
        raise ValueError("Invalid ship date, quantity, or sales value found.")
    orders["source_row_id"] = orders.source_row_id.astype("int64")
    orders["quantity"] = orders.quantity.astype("int64")

    # Postal code is optional; preserve missing values as NULL rather than guessing.
    def postal(value):
        if pd.isna(value):
            return pd.NA
        if isinstance(value, (int, float)) and float(value).is_integer():
            return str(int(value)).zfill(5)
        return str(value).strip()
    orders["postal_code"] = orders.postal_code.map(postal).astype("string")

    returns = returns_raw.rename(columns={"Order ID":"order_id","Region":"region","Returned":"returned"}).copy()
    for col in ["order_id","region","returned"]:
        returns[col] = normalize_text(returns[col])
    returns_exact_duplicates = int(returns.duplicated().sum())
    returns = returns.drop_duplicates()
    if returns.order_id.duplicated().any() or not returns.returned.eq("Yes").all():
        raise ValueError("Returns sheet contains duplicate IDs or unexpected Returned values.")

    people = people_raw.rename(columns={"Person":"regional_manager","Region":"region"}).copy()
    people["region"] = normalize_text(people.region)
    people["regional_manager"] = normalize_text(people.regional_manager)
    if people.region.duplicated().any():
        raise ValueError("People sheet must map one manager per region.")

    orders["is_returned"] = orders.order_id.isin(set(returns.order_id)).astype("int64")
    order_region_map = orders.groupby("order_id").region.agg(
        lambda values: values.value_counts().sort_values(ascending=False, kind="stable").index[0]
    ).to_dict()
    returns["order_region"] = returns.order_id.map(order_region_map)
    return_region_mismatches = returns[returns.region != returns.order_region]
    multi_region_orders = orders.groupby("order_id").region.nunique()
    multi_region_order_ids = multi_region_orders[multi_region_orders > 1].index.tolist()
    manager_map = people.set_index("region").regional_manager.to_dict()
    orders["regional_manager"] = orders.region.map(manager_map)
    if orders.regional_manager.isna().any():
        raise ValueError("A sales region has no matching regional manager.")

    customer_id_base_id_mismatches = int((orders.customer_id != orders.customer_base_id).sum())
    orders = orders.sort_values("source_row_id").reset_index(drop=True)
    clean_csv = orders.copy()
    clean_csv["order_date"] = clean_csv.order_date.dt.strftime("%Y-%m-%d")
    clean_csv["ship_date"] = clean_csv.ship_date.dt.strftime("%Y-%m-%d")

    calendar = pd.date_range(CALENDAR_START, CALENDAR_END, freq="D")
    observed_dates = pd.concat([orders.order_date, orders.ship_date])
    outside_calendar = observed_dates[(observed_dates < CALENDAR_START) | (observed_dates > CALENDAR_END)]
    if not outside_calendar.empty:
        raise ValueError("Source dates fall outside the configured date dimension calendar.")

    customers = orders[["customer_id","customer_base_id","customer_name","segment"]].drop_duplicates().sort_values("customer_id")
    if customers.customer_id.duplicated().any():
        raise ValueError("A source Customer ID maps to conflicting customer dimension attributes.")
    products = orders[["product_id","product_name","category","sub_category"]].drop_duplicates().sort_values("product_id")
    regions = sorted(people.region.unique())
    geographies = orders[["country","state","city","postal_code","region"]].drop_duplicates().sort_values(
        ["country","state","city","postal_code","region"], na_position="first")

    return {
        "orders_raw":orders_raw, "returns_raw":returns_raw, "people_raw":people_raw,
        "orders":orders, "returns":returns, "people":people, "clean_csv":clean_csv,
        "customers":customers, "products":products, "regions":regions, "manager_map":manager_map,
        "geographies":geographies, "calendar":calendar,
        "exact_duplicates":exact_duplicates, "returns_exact_duplicates":returns_exact_duplicates,
        "source_missing":{
            "Orders":source_nulls,
            "Returns":{str(k):int(v) for k,v in returns_raw.isna().sum().items()},
            "People":{str(k):int(v) for k,v in people_raw.isna().sum().items()},
        },
        "multi_region_order_ids":multi_region_order_ids,
        "return_region_mismatch_ids":return_region_mismatches.order_id.tolist(),
        "customer_id_count":int(orders.customer_id.nunique()),
        "customer_base_id_count":int(orders.customer_base_id.nunique()),
        "customer_id_base_id_mismatches":customer_id_base_id_mismatches,
    }


def load(model: dict) -> dict:
    """Build and execute the SQL Server import script, then validate the loaded warehouse."""
    if DB_NAME != "superstore_dw":
        raise ValueError("This project uses the fixed SQL Server database [superstore_dw].")
    regions=model["regions"]
    region_keys={value:index+1 for index,value in enumerate(regions)}
    customers=model["customers"]
    products=model["products"]
    geographies=model["geographies"]
    orders=model["orders"]
    ship_modes=sorted(orders.ship_mode.unique())
    priorities=sorted(orders.order_priority.unique())
    customer_keys={value:index+1 for index,value in enumerate(customers.customer_id)}
    product_keys={value:index+1 for index,value in enumerate(products.product_id)}
    ship_keys={value:index+1 for index,value in enumerate(ship_modes)}
    priority_keys={value:index+1 for index,value in enumerate(priorities)}
    geo_cols=["country","state","city","postal_code","region"]
    def geo_tuple(row):
        return tuple(None if pd.isna(row[col]) else str(row[col]) for col in geo_cols)
    geo_keys={geo_tuple(row):index+1 for index,(_,row) in enumerate(geographies.iterrows())}

    rows_by_table={}
    rows_by_table["dim_region"]=(
        ["region_key","region_name","regional_manager"],
        [(region_keys[region],region,model["manager_map"][region]) for region in regions])
    rows_by_table["dim_date"]=(
        ["date_key","full_date","year","quarter","month","month_name","day","day_of_week","is_weekend"],
        [(int(value.strftime("%Y%m%d")),value.date(),value.year,(value.month-1)//3+1,value.month,
          value.strftime("%B"),value.day,value.strftime("%A"),int(value.weekday()>=5)) for value in model["calendar"]])
    rows_by_table["dim_customer"]=(
        ["customer_key","customer_id","customer_base_id","customer_name","segment"],
        [(index+1,row.customer_id,row.customer_base_id,row.customer_name,row.segment)
         for index,row in enumerate(customers.itertuples(index=False))])
    rows_by_table["dim_product"]=(
        ["product_key","product_id","product_name","category","sub_category"],
        [(index+1,row.product_id,row.product_name,row.category,row.sub_category)
         for index,row in enumerate(products.itertuples(index=False))])
    geo_rows=[]
    for _,row in geographies.iterrows():
        geo_rows.append((geo_keys[geo_tuple(row)],row.country,row.state,row.city,
                         None if pd.isna(row.postal_code) else str(row.postal_code),region_keys[row.region]))
    rows_by_table["dim_geography"]=(
        ["geography_key","country","state","city","postal_code","region_key"],geo_rows)
    rows_by_table["dim_ship_mode"]=(
        ["ship_mode_key","ship_mode"],[(index+1,value) for index,value in enumerate(ship_modes)])
    rows_by_table["dim_order_priority"]=(
        ["priority_key","priority_name"],[(index+1,value) for index,value in enumerate(priorities)])

    calendar_keys={value.strftime("%Y-%m-%d"):int(value.strftime("%Y%m%d")) for value in model["calendar"]}
    sales_rows=[]
    for row in orders.itertuples(index=False):
        geography=tuple(None if pd.isna(getattr(row,col)) else str(getattr(row,col)) for col in geo_cols)
        sales_rows.append((int(row.source_row_id),row.order_id,calendar_keys[row.order_date.strftime("%Y-%m-%d")],
            calendar_keys[row.ship_date.strftime("%Y-%m-%d")],customer_keys[row.customer_id],product_keys[row.product_id],
            geo_keys[geography],region_keys[row.region],ship_keys[row.ship_mode],priority_keys[row.order_priority],
            float(row.sales),int(row.quantity),float(row.discount),float(row.profit),float(row.shipping_cost),bool(row.is_returned)))
    rows_by_table["fact_sales"]=(
        ["source_row_id","order_id","order_date_key","ship_date_key","customer_key","product_key","geography_key",
         "region_key","ship_mode_key","priority_key","sales","quantity","discount","profit","shipping_cost","is_returned"],sales_rows)
    rows_by_table["fact_returns"]=(
        ["order_id","source_region","region_key","return_count"],
        [(row.order_id,row.region,region_keys[row.order_region],1) for row in model["returns"].itertuples(index=False)])

    parts=["-- Generated by etl/run_etl.py for Microsoft SQL Server. Credentials are not included.",
           SCHEMA.read_text(encoding="utf-8-sig")]
    loaded={}
    for table in TABLES:
        columns,rows=rows_by_table[table]
        loaded[table]=len(rows)
        parts.extend(_insert_statements(table,columns,rows))
    parts.append("USE [superstore_dw];\nSELECT N'SQL Server warehouse loaded' AS status;\nGO")
    IMPORT_SQL.parent.mkdir(parents=True,exist_ok=True)
    IMPORT_SQL.write_text("\n\n".join(parts)+"\n",encoding="utf-8-sig")

    command=[SQLCMD,"-S",SERVER,"-E","-C","-b","-f","65001","-i",str(IMPORT_SQL)]
    result=subprocess.run(command,capture_output=True,text=True,cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f"sqlcmd failed ({result.returncode}). Check SQL Server, sqlcmd, and Windows permissions.\n{result.stdout}\n{result.stderr}")

    counts_sql=" + N'|' + ".join(f"CONVERT(nvarchar(20),(SELECT COUNT(*) FROM dbo.[{table}]))" for table in TABLES)
    verify_sql=("SET NOCOUNT ON; USE [superstore_dw]; SELECT "+counts_sql+
        " + N'|' + CONVERT(nvarchar(20),(SELECT COUNT(*) FROM dbo.dim_customer WHERE customer_id<>customer_base_id))"+
        " + N'|' + CONVERT(nvarchar(20),(SELECT COUNT(*) FROM dbo.fact_sales f LEFT JOIN dbo.dim_date od ON od.date_key=f.order_date_key LEFT JOIN dbo.dim_date sd ON sd.date_key=f.ship_date_key LEFT JOIN dbo.dim_customer c ON c.customer_key=f.customer_key LEFT JOIN dbo.dim_product p ON p.product_key=f.product_key LEFT JOIN dbo.dim_geography g ON g.geography_key=f.geography_key LEFT JOIN dbo.dim_region r ON r.region_key=f.region_key LEFT JOIN dbo.dim_ship_mode sm ON sm.ship_mode_key=f.ship_mode_key LEFT JOIN dbo.dim_order_priority op ON op.priority_key=f.priority_key WHERE od.date_key IS NULL OR sd.date_key IS NULL OR c.customer_key IS NULL OR p.product_key IS NULL OR g.geography_key IS NULL OR r.region_key IS NULL OR sm.ship_mode_key IS NULL OR op.priority_key IS NULL))")
    verify=subprocess.run([SQLCMD,"-S",SERVER,"-E","-C","-b","-h","-1","-W","-Q",verify_sql],
                         capture_output=True,text=True,cwd=ROOT)
    if verify.returncode:
        raise RuntimeError(f"SQL Server validation failed.\n{verify.stdout}\n{verify.stderr}")
    rows=[line.strip() for line in verify.stdout.splitlines() if "|" in line]
    if not rows:
        raise RuntimeError(f"Could not read SQL Server validation output.\n{verify.stdout}\n{verify.stderr}")
    actual=rows[-1].split("|")
    expected=[str(loaded[table]) for table in TABLES]+["0","0"]
    if actual!=expected:
        raise RuntimeError(f"SQL Server counts or relationships do not match. Expected {expected}, received {actual}.")
    return {"sqlserver_server":SERVER,"sqlserver_database":DB_NAME,"loaded_table_rows":loaded,
            "relationship_errors":0,"sqlserver_import_file":str(IMPORT_SQL.relative_to(ROOT)).replace("\\","/"),
            "sqlserver_import_size_bytes":IMPORT_SQL.stat().st_size}


def run() -> dict:
    """Orchestrate the three ETL stages and refresh all derived project outputs."""
    CLEAN_DIR.mkdir(parents=True,exist_ok=True)
    source=extract()
    model=transform(source)
    model["clean_csv"].to_csv(CLEAN_DIR/"cleaned_sales.csv",index=False,encoding="utf-8-sig")
    loaded=load(model)
    orders=model["orders"]
    report={
        "database_engine":"Microsoft SQL Server","database_name":DB_NAME,"database_server":SERVER,
        "schema_classification":"Snowflake Schema + Fact Constellation (Galaxy)",
        "source_workbook":SOURCE.name,
        "source_sheets":{"Orders":len(model["orders_raw"]),"Returns":len(model["returns_raw"]),"People":len(model["people_raw"])},
        "exact_duplicate_rows_by_source_sheet":{"Orders":model["exact_duplicates"],"Returns":model["returns_exact_duplicates"],"People":int(model["people_raw"].duplicated().sum())},
        "missing_values_by_source_sheet":model["source_missing"],
        "missing_values_policy":{"required_fields":"Fail the ETL and report the affected column/field; preserve original workbook and do not invent replacement values.","optional_postal_code":"Keep as NULL; never infer postal codes from city/state."},
        "cleaned_sales_rows":len(orders),"distinct_orders":int(orders.order_id.nunique()),"returned_orders":int(model["returns"].order_id.nunique()),
        "returned_sales_lines":int(orders.is_returned.sum()),"source_customer_ids":model["customer_id_count"],
        "distinct_customer_base_ids":model["customer_base_id_count"],
        "distinct_customer_names":int(orders.customer_name.nunique()),
        "customer_base_id_rule":"equal to customer_id; no suffix is removed.",
        "customer_id_base_id_mismatches":model["customer_id_base_id_mismatches"],
        "orders_with_lines_across_multiple_regions":len(model["multi_region_order_ids"]),"multi_region_order_ids":model["multi_region_order_ids"],
        "returned_order_region_mismatches_corrected_to_order_line_majority":len(model["return_region_mismatch_ids"]),"returned_order_region_mismatch_ids":model["return_region_mismatch_ids"],
        "duplicate_source_row_ids_after_cleaning":int(orders.source_row_id.duplicated().sum()),
        "order_date_min":orders.order_date.min().strftime("%Y-%m-%d"),"order_date_max":orders.order_date.max().strftime("%Y-%m-%d"),
        "ship_date_min":orders.ship_date.min().strftime("%Y-%m-%d"),"ship_date_max":orders.ship_date.max().strftime("%Y-%m-%d"),
        "ship_date_before_order_date":int((orders.ship_date<orders.order_date).sum()),"negative_sales_rows":int((orders.sales<0).sum()),
        "nonpositive_quantity_rows":int((orders.quantity<=0).sum()),
        "date_dimension_calendar":{"start":CALENDAR_START.strftime("%Y-%m-%d"),"end":CALENDAR_END.strftime("%Y-%m-%d"),"rows":len(model["calendar"]),"continuous":True},
        **loaded,
        "design_notes":[
            "dim_geography references dim_region (snowflake relationship).",
            "dim_region is conformed across FactSales and FactReturns; FactSales also retains region_key for direct regional grouping and consistent aggregation across both facts.",
            "customer_base_id is identical to customer_id per the project rule. Customer names remain descriptive attributes in dim_customer; facts reference the dimension through customer_key.",
            "Return dates are absent from the source and are not inferred."
        ]
    }
    (CLEAN_DIR/"data_quality_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return report


if __name__=="__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False))
