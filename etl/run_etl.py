"""Extract, transform, and load the Superstore warehouse into MySQL."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pandas as pd
import pymysql

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source" / "Sample_Superstore_USA_original.xls"
CLEAN_DIR = ROOT / "data" / "processed"
SCHEMA = ROOT / "sql" / "schema.sql"
DUMP = ROOT / "database" / "superstore_dw_dump.sql"
DB_NAME = os.getenv("MYSQL_DATABASE", "superstore_dw")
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


def mysql_connect(database: str | None = None):
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        autocommit=False,
    )


def _insert_many(cursor, sql: str, rows: list[tuple], batch_size: int = 1000) -> None:
    for start in range(0, len(rows), batch_size):
        cursor.executemany(sql, rows[start:start + batch_size])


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

    # The workbook does not define the trailing four-character suffix. We retain it
    # in customer_id and expose the prefix as an explicitly inferred grouping key.
    if orders.customer_id.str.len().le(4).any():
        raise ValueError("Customer ID is too short to derive customer_base_id.")
    orders["customer_base_id"] = orders.customer_id.str[:-4]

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

    customer_name_conflicts = int((orders.groupby("customer_base_id").customer_name.nunique() > 1).sum())
    base_id_by_name_conflicts = int((orders.groupby("customer_name").customer_base_id.nunique() > 1).sum())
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
        "customer_base_name_conflicts":customer_name_conflicts,
        "customer_name_base_conflicts":base_id_by_name_conflicts,
    }


def load(model: dict) -> dict:
    """Create/update the MySQL schema and load a full refresh of dimensions and facts."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", DB_NAME):
        raise ValueError("MYSQL_DATABASE may contain only letters, numbers, and underscores.")
    admin = None
    try:
        admin = mysql_connect()
        with admin.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
        admin.commit()
    except pymysql.MySQLError as exc:
        raise RuntimeError(f"Cannot create/connect to MySQL database '{DB_NAME}'. Check MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, and CREATE DATABASE permission. Original error: {exc}") from exc
    finally:
        if admin:
            admin.close()

    conn = mysql_connect(DB_NAME)
    try:
        with conn.cursor() as cursor:
            statements = [statement.strip() for statement in SCHEMA.read_text(encoding="utf-8-sig").split(";") if statement.strip()]
            for statement in statements:
                if statement.startswith("--"):
                    lines=statement.splitlines()
                    while lines and lines[0].lstrip().startswith("--"):
                        lines.pop(0)
                    statement="\n".join(lines).strip()
                if statement and not statement.upper().startswith(("CREATE DATABASE","USE ")):
                    cursor.execute(statement)

            # Migrate a warehouse created by the earlier Stage 2 version.
            cursor.execute("SHOW COLUMNS FROM dim_customer LIKE 'customer_base_id'")
            needs_customer_migration = cursor.fetchone() is None
            if needs_customer_migration:
                cursor.execute("ALTER TABLE dim_customer ADD COLUMN customer_base_id VARCHAR(16) NOT NULL DEFAULT '' AFTER customer_id")
                cursor.execute("ALTER TABLE dim_customer ADD KEY ix_customer_base_id (customer_base_id)")
                cursor.execute("ALTER TABLE dim_customer MODIFY COLUMN customer_base_id VARCHAR(16) NOT NULL")

            # Delete children before parents so the existing foreign keys remain enabled.
            for table in ["fact_returns","fact_sales","dim_geography","dim_order_priority","dim_ship_mode","dim_region","dim_product","dim_customer","dim_date"]:
                cursor.execute(f"DELETE FROM `{table}`")

            regions=model["regions"]
            region_keys={value:index+1 for index,value in enumerate(regions)}
            customers=model["customers"]
            products=model["products"]
            geographies=model["geographies"]
            ship_modes=sorted(model["orders"].ship_mode.unique())
            priorities=sorted(model["orders"].order_priority.unique())
            customer_keys={value:index+1 for index,value in enumerate(customers.customer_id)}
            product_keys={value:index+1 for index,value in enumerate(products.product_id)}
            ship_keys={value:index+1 for index,value in enumerate(ship_modes)}
            priority_keys={value:index+1 for index,value in enumerate(priorities)}
            geo_cols=["country","state","city","postal_code","region"]
            def geo_tuple(row):
                return tuple(None if pd.isna(row[col]) else str(row[col]) for col in geo_cols)
            geo_keys={geo_tuple(row):index+1 for index,(_,row) in enumerate(geographies.iterrows())}

            _insert_many(cursor,"INSERT INTO dim_region (region_key,region_name,regional_manager) VALUES (%s,%s,%s)",
                         [(region_keys[region],region,model["manager_map"][region]) for region in regions])
            date_rows=[]
            for value in model["calendar"]:
                date_rows.append((int(value.strftime("%Y%m%d")),value.date(),value.year,(value.month-1)//3+1,value.month,
                                  value.strftime("%B"),value.day,value.strftime("%A"),int(value.weekday()>=5)))
            _insert_many(cursor,"INSERT INTO dim_date (date_key,full_date,year,quarter,month,month_name,day,day_of_week,is_weekend) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",date_rows)
            _insert_many(cursor,"INSERT INTO dim_customer (customer_key,customer_id,customer_base_id,customer_name,segment) VALUES (%s,%s,%s,%s,%s)",
                         [(index+1,row.customer_id,row.customer_base_id,row.customer_name,row.segment) for index,row in enumerate(customers.itertuples(index=False))])
            _insert_many(cursor,"INSERT INTO dim_product (product_key,product_id,product_name,category,sub_category) VALUES (%s,%s,%s,%s,%s)",
                         [(index+1,row.product_id,row.product_name,row.category,row.sub_category) for index,row in enumerate(products.itertuples(index=False))])
            geo_rows=[]
            for _,row in geographies.iterrows():
                geo_rows.append((geo_keys[geo_tuple(row)],row.country,row.state,row.city,None if pd.isna(row.postal_code) else str(row.postal_code),region_keys[row.region]))
            _insert_many(cursor,"INSERT INTO dim_geography (geography_key,country,state,city,postal_code,region_key) VALUES (%s,%s,%s,%s,%s,%s)",geo_rows)
            _insert_many(cursor,"INSERT INTO dim_ship_mode (ship_mode_key,ship_mode) VALUES (%s,%s)",[(index+1,value) for index,value in enumerate(ship_modes)])
            _insert_many(cursor,"INSERT INTO dim_order_priority (priority_key,priority_name) VALUES (%s,%s)",[(index+1,value) for index,value in enumerate(priorities)])

            orders=model["orders"]
            calendar_keys={value.strftime("%Y-%m-%d"):int(value.strftime("%Y%m%d")) for value in model["calendar"]}
            sales_rows=[]
            for row in orders.itertuples(index=False):
                geography=tuple(None if pd.isna(getattr(row,col)) else str(getattr(row,col)) for col in geo_cols)
                sales_rows.append((row.source_row_id,row.order_id,calendar_keys[row.order_date.strftime("%Y-%m-%d")],
                    calendar_keys[row.ship_date.strftime("%Y-%m-%d")],customer_keys[row.customer_id],product_keys[row.product_id],
                    geo_keys[geography],region_keys[row.region],ship_keys[row.ship_mode],priority_keys[row.order_priority],
                    float(row.sales),int(row.quantity),float(row.discount),float(row.profit),float(row.shipping_cost),int(row.is_returned)))
            sales_sql="INSERT INTO fact_sales (source_row_id,order_id,order_date_key,ship_date_key,customer_key,product_key,geography_key,region_key,ship_mode_key,priority_key,sales,quantity,discount,profit,shipping_cost,is_returned) VALUES ("+",".join(["%s"]*16)+")"
            _insert_many(cursor,sales_sql,sales_rows)
            _insert_many(cursor,"INSERT INTO fact_returns (order_id,source_region,region_key,return_count) VALUES (%s,%s,%s,1)",
                         [(row.order_id,row.region,region_keys[row.order_region]) for row in model["returns"].itertuples(index=False)])
        conn.commit()
        counts={}
        with conn.cursor() as cursor:
            for table in TABLES:
                cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
                counts[table]=cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM fact_sales fs LEFT JOIN dim_date d ON fs.order_date_key=d.date_key LEFT JOIN dim_customer c ON fs.customer_key=c.customer_key LEFT JOIN dim_geography g ON fs.geography_key=g.geography_key LEFT JOIN dim_region r ON fs.region_key=r.region_key WHERE d.date_key IS NULL OR c.customer_key IS NULL OR g.geography_key IS NULL OR r.region_key IS NULL")
            relationship_errors=cursor.fetchone()[0]
            cursor.execute("SELECT MIN(full_date), MAX(full_date), COUNT(DISTINCT full_date), COUNT(*) FROM dim_date")
            calendar_summary=cursor.fetchone()
        if counts["fact_sales"]!=len(model["orders"]) or counts["fact_returns"]!=len(model["returns"]):
            raise ValueError("Loaded fact row counts do not match cleaned source data.")
        if relationship_errors:
            raise ValueError(f"Missing dimension matches in {relationship_errors} sales rows.")
        return {"loaded_table_rows":counts,"relationship_errors":relationship_errors,
                "date_dimension":{"min":str(calendar_summary[0]),"max":str(calendar_summary[1]),
                                  "distinct_dates":calendar_summary[2],"rows":calendar_summary[3]}}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _sql_literal(value) -> str:
    from datetime import date, datetime
    from decimal import Decimal
    if value is None:
        return "NULL"
    if isinstance(value,bool):
        return "1" if value else "0"
    if isinstance(value,(int,Decimal)):
        return str(value)
    if isinstance(value,float):
        return repr(value)
    if isinstance(value,datetime):
        return "'"+value.strftime("%Y-%m-%d %H:%M:%S")+"'"
    if isinstance(value,date):
        return "'"+value.isoformat()+"'"
    if isinstance(value,bytes):
        return "X'"+value.hex()+"'"
    return "CONVERT(X'"+str(value).encode("utf-8").hex()+"' USING utf8mb4)"


def export_dump() -> dict:
    """Export the live MySQL schema and rows as a portable logical SQL dump."""
    conn=mysql_connect(DB_NAME)
    try:
        schema_lines=SCHEMA.read_text(encoding="utf-8-sig").splitlines()
        create_db=next(line for line in schema_lines if line.upper().startswith("CREATE DATABASE"))
        use_db=next(line for line in schema_lines if line.upper().startswith("USE "))
        table_ddl="\n".join(line for line in schema_lines if not line.upper().startswith(("CREATE DATABASE","USE ")) and not line.startswith("--"))
        output=["-- Full export of the Superstore MySQL warehouse.","-- Generated by etl/run_etl.py - credentials are not included.",create_db,use_db,
                "SET FOREIGN_KEY_CHECKS=0;"]
        for table in reversed(TABLES):
            output.append(f"DROP TABLE IF EXISTS `{table}`;")
        output.extend(["SET FOREIGN_KEY_CHECKS=1;",table_ddl])
        counts={}
        with conn.cursor() as cursor:
            for table in TABLES:
                cursor.execute(f"SELECT * FROM `{table}`")
                columns=[item[0] for item in cursor.description]
                rows=cursor.fetchall()
                counts[table]=len(rows)
                if not rows:
                    continue
                prefix=f"INSERT INTO `{table}` ("+", ".join(f"`{col}`" for col in columns)+") VALUES\n"
                for start in range(0,len(rows),250):
                    values=",\n".join("("+", ".join(_sql_literal(value) for value in row)+")" for row in rows[start:start+250])
                    output.append(prefix+values+";")
        DUMP.parent.mkdir(parents=True,exist_ok=True)
        DUMP.write_text("\n\n".join(output)+"\n",encoding="utf-8")
        return {"mysql_export_file":str(DUMP.relative_to(ROOT)).replace("\\","/"),"mysql_export_size_bytes":DUMP.stat().st_size,"mysql_export_rows":counts}
    finally:
        conn.close()


def run() -> dict:
    """Orchestrate the three ETL stages and refresh all derived project outputs."""
    CLEAN_DIR.mkdir(parents=True,exist_ok=True)
    source=extract()
    model=transform(source)
    model["clean_csv"].to_csv(CLEAN_DIR/"cleaned_sales.csv",index=False,encoding="utf-8-sig")
    loaded=load(model)
    exported=export_dump()
    orders=model["orders"]
    report={
        "database_engine":"MySQL","database_name":DB_NAME,"schema_classification":"Snowflake Schema + Fact Constellation (Galaxy)",
        "source_workbook":SOURCE.name,
        "source_sheets":{"Orders":len(model["orders_raw"]),"Returns":len(model["returns_raw"]),"People":len(model["people_raw"])},
        "exact_duplicate_rows_by_source_sheet":{"Orders":model["exact_duplicates"],"Returns":model["returns_exact_duplicates"],"People":int(model["people_raw"].duplicated().sum())},
        "missing_values_by_source_sheet":model["source_missing"],
        "missing_values_policy":{"required_fields":"Fail the ETL and report the affected column/field; preserve original workbook and do not invent replacement values.","optional_postal_code":"Keep as NULL; never infer postal codes from city/state."},
        "cleaned_sales_rows":len(orders),"distinct_orders":int(orders.order_id.nunique()),"returned_orders":int(model["returns"].order_id.nunique()),
        "returned_sales_lines":int(orders.is_returned.sum()),"source_customer_ids":model["customer_id_count"],
        "distinct_customer_base_ids_inferred":model["customer_base_id_count"],
        "distinct_customer_names":int(orders.customer_name.nunique()),
        "customer_base_id_rule":"customer_id without its last four characters; suffix meaning is not defined in the workbook.",
        "customer_base_id_name_conflicts":model["customer_base_name_conflicts"],"customer_name_base_id_conflicts":model["customer_name_base_conflicts"],
        "orders_with_lines_across_multiple_regions":len(model["multi_region_order_ids"]),"multi_region_order_ids":model["multi_region_order_ids"],
        "returned_order_region_mismatches_corrected_to_order_line_majority":len(model["return_region_mismatch_ids"]),"returned_order_region_mismatch_ids":model["return_region_mismatch_ids"],
        "duplicate_source_row_ids_after_cleaning":int(orders.source_row_id.duplicated().sum()),
        "order_date_min":orders.order_date.min().strftime("%Y-%m-%d"),"order_date_max":orders.order_date.max().strftime("%Y-%m-%d"),
        "ship_date_min":orders.ship_date.min().strftime("%Y-%m-%d"),"ship_date_max":orders.ship_date.max().strftime("%Y-%m-%d"),
        "ship_date_before_order_date":int((orders.ship_date<orders.order_date).sum()),"negative_sales_rows":int((orders.sales<0).sum()),
        "nonpositive_quantity_rows":int((orders.quantity<=0).sum()),
        "date_dimension_calendar":{"start":CALENDAR_START.strftime("%Y-%m-%d"),"end":CALENDAR_END.strftime("%Y-%m-%d"),"rows":len(model["calendar"]),"continuous":True},
        **loaded,**exported,
        "design_notes":[
            "dim_geography references dim_region (snowflake relationship).",
            "dim_region is conformed across FactSales and FactReturns; FactSales also retains region_key for direct regional grouping and consistent aggregation across both facts.",
            "The suffix removed to form customer_base_id is not described by the source; its distinct count is an inferred grouping, not a source-certified count of real people.",
            "Return dates are absent from the source and are not inferred."
        ]
    }
    (CLEAN_DIR/"data_quality_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return report


if __name__=="__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False))
