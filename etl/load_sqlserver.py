"""Copy the loaded MySQL warehouse into the local Microsoft SQL Server instance."""
from __future__ import annotations
import os
import subprocess
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import pymysql

ROOT=Path(__file__).resolve().parents[1]
SCHEMA=ROOT/'sql'/'sqlserver_schema.sql'
OUTPUT=ROOT/'database'/'superstore_dw_sqlserver_import.sql'
TABLES=['dim_date','dim_customer','dim_product','dim_region','dim_geography','dim_ship_mode','dim_order_priority','fact_sales','fact_returns']


def mysql_connection():
    return pymysql.connect(host=os.getenv('MYSQL_HOST','127.0.0.1'),port=int(os.getenv('MYSQL_PORT','3306')),
        user=os.getenv('MYSQL_USER','root'),password=os.getenv('MYSQL_PASSWORD',''),
        database=os.getenv('MYSQL_DATABASE','superstore_dw'),charset='utf8mb4')


def literal(value):
    if value is None: return 'NULL'
    if isinstance(value,bool): return '1' if value else '0'
    if isinstance(value,(int,Decimal)): return str(value)
    if isinstance(value,float): return repr(value)
    if isinstance(value,datetime): return "CONVERT(datetime2, N'"+value.strftime('%Y-%m-%d %H:%M:%S.%f')+"', 121)"
    if isinstance(value,date): return "CONVERT(date, N'"+value.isoformat()+"', 23)"
    if isinstance(value,bytes): return '0x'+value.hex()
    return "N'"+str(value).replace("'","''")+"'"


def build_import_script():
    conn=mysql_connection()
    try:
        parts=['-- Generated from MySQL superstore_dw for Microsoft SQL Server.',
               '-- Executing this script recreates the project tables in [superstore_dw].',
               SCHEMA.read_text(encoding='utf-8-sig')]
        loaded={}
        with conn.cursor() as cursor:
            for table in TABLES:
                cursor.execute(f'SELECT * FROM `{table}` ORDER BY 1')
                columns=[item[0] for item in cursor.description]
                rows=cursor.fetchall()
                loaded[table]=len(rows)
                identity={'fact_sales':['sales_key'],'fact_returns':['return_key']}.get(table,[])
                keep=[(index,col) for index,col in enumerate(columns) if col not in identity]
                target_columns=', '.join(f'[{col}]' for _,col in keep)
                batch_size=350
                for start in range(0,len(rows),batch_size):
                    values=',\n'.join('('+', '.join(literal(row[index]) for index,_ in keep)+')' for row in rows[start:start+batch_size])
                    parts.append(f'INSERT INTO dbo.[{table}] ({target_columns}) VALUES\n{values};\nGO')
        parts.append("USE [superstore_dw];\nSELECT N'SQL Server warehouse loaded' AS status, (SELECT COUNT(*) FROM dbo.fact_sales) AS fact_sales_rows, (SELECT COUNT(*) FROM dbo.fact_returns) AS fact_returns_rows, (SELECT COUNT(*) FROM dbo.dim_date) AS dim_date_rows, (SELECT COUNT(DISTINCT customer_base_id) FROM dbo.dim_customer) AS customer_base_ids;\nGO")
        OUTPUT.parent.mkdir(parents=True,exist_ok=True)
        OUTPUT.write_text('\n\n'.join(parts)+'\n',encoding='utf-8-sig')
        return loaded
    finally:
        conn.close()


def run():
    loaded=build_import_script()
    server=os.getenv('SQLSERVER_SERVER','localhost')
    sqlcmd=os.getenv('SQLCMD','sqlcmd')
    command=[sqlcmd,'-S',server,'-E','-C','-b','-f','65001','-i',str(OUTPUT)]
    result=subprocess.run(command,capture_output=True,text=True,cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f'sqlcmd failed ({result.returncode}).\n{result.stdout}\n{result.stderr}')
    verify_sql=("SET NOCOUNT ON; USE [superstore_dw]; "
        "SELECT CONCAT((SELECT COUNT(*) FROM dbo.fact_sales),'|',(SELECT COUNT(*) FROM dbo.fact_returns),'|',(SELECT COUNT(*) FROM dbo.dim_date),'|',(SELECT COUNT(DISTINCT customer_base_id) FROM dbo.dim_customer),'|',(SELECT COUNT(*) FROM dbo.fact_sales f LEFT JOIN dbo.dim_customer c ON c.customer_key=f.customer_key LEFT JOIN dbo.dim_date d ON d.date_key=f.order_date_key WHERE c.customer_key IS NULL OR d.date_key IS NULL));")
    verify=subprocess.run([sqlcmd,'-S',server,'-E','-C','-b','-h','-1','-W','-s','|','-Q',verify_sql],capture_output=True,text=True,cwd=ROOT)
    if verify.returncode:
        raise RuntimeError(f'SQL Server validation failed.\n{verify.stdout}\n{verify.stderr}')
    rows=[line.strip() for line in verify.stdout.splitlines() if line.strip()]
    actual=rows[-1].split('|')
    expected=['9994','227','1827','793','0']
    if actual!=expected:
        raise RuntimeError(f'SQL Server counts/relationships do not match. Expected {expected}, received {actual}.')
    return {'server':server,'database':'superstore_dw','loaded_table_rows':loaded,
            'validation':'PASS','sqlserver_import_file':str(OUTPUT.relative_to(ROOT)).replace('\\','/')}

if __name__=='__main__':
    import json
    print(json.dumps(run(),indent=2))
