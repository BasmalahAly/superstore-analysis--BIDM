# Superstore Sales Analysis — BIDM Project

An end-to-end Business Intelligence and Data Mining project using the Superstore USA retail dataset. It covers the business problem, data preparation, SQL Server data warehousing, OLAP analysis, Power BI reporting, Python data mining, and an interactive Streamlit dashboard.

**Live dashboard:** [Open the Superstore dashboard](https://superstore-analysis--bidm-svpham4wfknwrxrj3bbrde.streamlit.app/)

## Project workflow

1. **Business problem and KPIs** — define the Superstore business context and the questions the analysis should answer.
2. **Data preparation and quality** — read the workbook sheets, clean and validate the records, and prepare warehouse tables and feature datasets.
3. **Data warehouse** — load facts and dimensions into SQL Server database `superstore_dw`.
4. **OLAP analysis** — query the warehouse using Roll-up, Drill-down, Slice, Dice, and Pivot.
5. **BI reporting** — build the Power BI report and the Python Streamlit dashboard from warehouse data.
6. **Data Mining (Stage 4)** — engineer customer, order, and basket features, then run customer clustering, loss-making line classification, and association-rule mining.
7. **Deployment and reporting** — publish the Streamlit dashboard using a SQLite snapshot of the warehouse and document the KPI and Data Mining results.

```text
Excel source → Python ETL → SQL Server Data Warehouse
                              ├── OLAP operations (T-SQL)
                              ├── Power BI report (.pbix)
                              ├── Data Mining feature pipeline → model results
                              └── Streamlit dashboard
                                   ├── Local: SQL Server
                                   └── Hosted: exported SQLite snapshot
```

The repository includes two dashboard deliverables: the Power BI report (`.pbix`) and the Python Streamlit application. The OLAP work consists of analytical T-SQL queries over the warehouse (not a separate Analysis Services cube). The Streamlit dashboard queries the warehouse tables locally and performs interactive aggregations; its hosted version uses a SQLite snapshot exported from those same warehouse tables. The Data Mining stage uses engineered feature files and outputs reproducible model and association-rule results.

## Repository contents

| Path | Purpose |
| --- | --- |
| `etl/run_etl.py` | Extracts the Orders, Returns, and People sheets, cleans and transforms the data, creates warehouse load SQL, and produces processed outputs. |
| `etl/load_sqlserver.py` | Compatibility entry point for the ETL loader. |
| `sql/schema.sql` | SQL Server dimensional schema definition. |
| `sql/olap_operations.sql` | Five OLAP-style analytical operations against `superstore_dw`. |
| `database/superstore_dw_import.sql` | Generated SQL Server script to create and populate the warehouse. |
| `database/load_warehouse.py` | Loads the checked-in SQL script through ODBC, without requiring SSMS or `sqlcmd`. It asks for `REBUILD` if the database already exists because the script recreates project tables. |
| `database/export_dashboard_snapshot.py` | Queries the SQL Server warehouse and exports the dashboard dataset to SQLite for hosting. |
| `app.py` | Streamlit dashboard, with Plotly charts and dynamic filters. |
| `Super Store PowerBi.pbix` | Power BI report/dashboard file for interactive business reporting. Open it with Power BI Desktop; its SQL Server model is described in `TEAM_HANDOFF.md`. |
| `data/processed/` | Cleaned sales extract, data-quality report, and data-quality documentation. |
| `data/processed/01_Data_Quality_Report_Documentation.pdf` | Human-readable data-quality documentation. |
| `data/features/` | Engineered customer, order, basket, and mining feature datasets, plus a feature dictionary used by Stage 4. |
| `data/data_mining/` | Data Mining outputs: customer cluster assignments and profiles, cluster selection scores, classification metrics and coefficients, and association rules. |
| `data/deploy/superstore_dashboard.sqlite` | SQLite deployment snapshot used by the hosted dashboard. It is a copy of a warehouse query, not the source of truth. |
| `data/source/Sample_Superstore_USA_original.xls` | Source workbook at the path expected by `etl/run_etl.py`. A copy of the original workbook is also in the project root. |
| `Sample+-+Superstore+(USA) - RAW DATA.xls` | Original Superstore workbook included at the repository root. |
| `database/superstore_dw.bak` | SQL Server backup of the warehouse. |
| `docs/schema.png`, `docs/schema.svg` | Visual diagrams of the dimensional warehouse schema. |
| `docs/Business Problem and Context.pdf` | Business problem and project context. |
| `docs/dashboard_results_report.md` | KPI results, findings, recommendations, and interpretation limits. |
| `docs/Data Mining/Data_Mining_Report.md` | Data Mining methods, results, validation, and limitations. |
| `notebooks/data_mining.py` | Reproducible Python pipeline for the Stage 4 Data Mining models and report. |
| `notebooks/stage4_python_analysis.ipynb` | Stage 4 Python analysis notebook. |
| `notebooks/requirements_stage4.txt` | Additional libraries needed for Data Mining and notebook analysis. |
| `docs/stage 4/Stage4_Python_Analysis_Report.docx` | Stage 4 Python analysis report. |
| `docs/OLAP_Stage3_Nourhan_EN.docx-3db1981c.docx` | OLAP stage documentation. |
| `TEAM_HANDOFF.md` | Team handoff notes, warehouse details, and Power BI connection guidance. |
| `.gitignore` | Local files and generated Python artifacts excluded from Git. |
| `requirements.txt` | Python dependencies. |
| `packages.txt` | System package requirement used by the hosted environment. |

## Data warehouse

The SQL Server database is named **`superstore_dw`**. Its dimensional model uses a **Snowflake Schema with a Fact Constellation (Galaxy)**: sales and returns are separate fact tables, and they share dimensions such as region.

- `fact_sales`: 9,994 rows at product-line grain. Measures include sales, quantity, discount, profit, and shipping cost.
- `fact_returns`: 227 rows at returned-order grain. The source records the returned order and region, but not the returned product, quantity, date, value, or reason.
- Dimensions: `dim_date`, `dim_customer`, `dim_product`, `dim_region`, `dim_geography`, `dim_ship_mode`, and `dim_order_priority`.

See the [schema diagram](docs/schema.png) or [SQL schema](sql/schema.sql) for table relationships and columns.

## OLAP analysis

Run `sql/olap_operations.sql` against `superstore_dw` to demonstrate five OLAP operations:

1. **Roll-up** — aggregate sales and profit from quarter to year and grand total.
2. **Drill-down** — break category performance down to sub-category.
3. **Slice** — focus on Technology and compare results by year.
4. **Dice** — filter multiple product, region, and year members together.
5. **Pivot** — display category sales with years as columns.

These are T-SQL queries over the warehouse's fact and dimension tables. They demonstrate multidimensional analysis; they do not require a separate Analysis Services cube.

## Power BI dashboard

The repository includes [`Super Store PowerBi.pbix`](Super%20Store%20PowerBi.pbix), the team's interactive Power BI report. The file contains **Home**, **Sales**, and **Returns** pages, with KPI cards, slicers, and visuals including column, bar, pie, and donut charts. Open it in **Power BI Desktop** to explore the report. `TEAM_HANDOFF.md` documents the intended SQL Server source (`superstore_dw`), Windows Authentication, dimension relationships, use of `dim_date` as the date table, and returned-order measures from `fact_returns`. The `.pbix` is a separate report deliverable; the Streamlit app does not embed or call Power BI.

## Data Mining (Stage 4)

The Stage 4 analysis is implemented in [`notebooks/data_mining.py`](notebooks/data_mining.py) and [`notebooks/stage4_python_analysis.ipynb`](notebooks/stage4_python_analysis.ipynb). It uses the engineered datasets in `data/features/` and produces result files in `data/data_mining/`.

The analysis applies three techniques selected for the available data:

1. **Customer segmentation:** K-means clustering compares candidate values of *k* and selects three groups using a sampled silhouette score. Cluster profiles summarize order frequency, sales, profit, discount, returns, recency, and category mix.
2. **Loss-making line classification:** balanced, regularized Logistic Regression predicts whether a sales line has negative profit. Evaluation uses an order-level train/test split and includes precision, recall, F1, balanced accuracy, ROC-AUC, and PR-AUC.
3. **Sub-category association rules:** order baskets are analyzed for sub-category co-occurrence using support, confidence, and lift.

The results and interpretation guidance are in [`docs/Data Mining/Data_Mining_Report.md`](docs/Data%20Mining/Data_Mining_Report.md). The Stage 4 analysis report is [`docs/stage 4/Stage4_Python_Analysis_Report.docx`](docs/stage%204/Stage4_Python_Analysis_Report.docx). For the current output files, use `data/data_mining/` (some generated report text may refer to an earlier `data/mining/` path).

Current results include three customer clusters (selected from *k* = 2–6 using silhouette score), held-out loss-classification accuracy of **91.15%** and average precision of **93.25%**, and **129** sub-category association rules that meet the report's thresholds. These are model and descriptive-analysis results, not causal claims or guaranteed future performance.

### Re-run the Data Mining pipeline

From the repository root, install the additional dependencies and pass the repository path to the script:

```powershell
python -m pip install -r notebooks\requirements_stage4.txt
python notebooks\data_mining.py .
```

The script reads `data/features/`, writes model outputs to `data/data_mining/`, and refreshes the Markdown results report under `docs/Data Mining/`.

## Python dashboard

The Streamlit dashboard in [`app.py`](app.py) includes three sections:

- **Overview:** KPI cards; a monthly sales area chart; a category-to-sub-category sales treemap; and a regional sales-versus-profit bubble chart.
- **Sales & Profit:** a horizontal profit-by-sub-category bar chart; a product discount-versus-profit bubble chart; a dual-axis monthly sales and profit chart; and a sales seasonality heatmap.
- **Returns:** a regional return-rate bar chart; returned orders by order month; category-level return-rate comparisons; and a returned-order summary table.

Date, region, category, sub-category, customer segment, and product filters update the displayed KPIs and charts. The dashboard uses Streamlit for the application and Plotly for interactive charts.

The dashboard code and deployment files are accompanied by a [dashboard results report](docs/dashboard_results_report.md).

### Dashboard data sources

- **Local Windows run:** connects to SQL Server using Windows Authentication and an installed SQL Server ODBC driver.
- **Hosted app:** reads `data/deploy/superstore_dashboard.sqlite`, a SQLite snapshot exported from the SQL Server warehouse. Streamlit Community Cloud cannot connect to a SQL Server running only on a developer's computer, so the snapshot provides the hosted app with its data.

## Run the dashboard locally

### Requirements

- Windows with Python 3.10 or newer.
- SQL Server (the project has been used with SQL Server Express).
- A SQL Server ODBC driver, such as ODBC Driver 18 or 17.
- Access to the `superstore_dw` database.

From PowerShell in the project folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SQLSERVER_SERVER = "localhost\SQLEXPRESS"
$env:SQLSERVER_DATABASE = "superstore_dw"
streamlit run app.py
```

Change `SQLSERVER_SERVER` if your SQL Server instance has a different name. The app uses Windows Authentication for a local SQL Server connection.

### Create or reload the warehouse

The simplest way to load the included SQL import script is:

```powershell
python database\load_warehouse.py
```

Set the server first if needed:

```powershell
$env:SQLSERVER_SERVER = "localhost\SQLEXPRESS"
python database\load_warehouse.py
```

This requires SQL Server and an installed ODBC driver, but not SSMS. **The import script drops and rebuilds the project's warehouse tables.** If the database already exists, the loader asks you to type `REBUILD` before proceeding.

### Regenerate the warehouse from the source workbook

`etl/run_etl.py` expects the workbook at:

```text
data/source/Sample_Superstore_USA_original.xls
```

Place the source workbook at that path, then install the requirements and run:

```powershell
python etl\run_etl.py
```

The ETL creates cleaned outputs in `data/processed/` and loads the SQL Server warehouse. It uses `SQLSERVER_SERVER` (default: `localhost`) and requires the SQL Server command-line utility `sqlcmd` for its generated load script. The included checked-in import script can instead be loaded with `database/load_warehouse.py` without `sqlcmd`.

## Refresh the hosted dashboard data

After updating the local SQL Server warehouse, export a new deployment snapshot:

```powershell
python database\export_dashboard_snapshot.py
```

The script writes `data/deploy/superstore_dashboard.sqlite`. Commit and push the updated snapshot to the repository for the hosted app to use it. The export connects using Windows Authentication; set `SQLSERVER_SERVER` and `SQLSERVER_DATABASE` if your local settings differ.

## KPI results and findings

The report covers 2012–2015 and 9,994 sales lines across 4,998 distinct orders.

| KPI | Result |
| --- | ---: |
| Total sales | $2,297,200.86 |
| Total profit | $286,397.02 |
| Profit margin | 12.47% |
| Average order value | $459.62 |
| Quantity sold | 37,873 |
| Average discount per sales line | 15.62% |
| Returned orders | 227 |
| Order return rate | 4.54% |

Technology generated the highest category sales and profit. Furniture had similar sales but a much lower profit margin. Tables had the largest sub-category loss. The detailed results, annual trends, discount bands, regional return rates, recommendations, and data limitations are in the [Dashboard Results Report](docs/dashboard_results_report.md).

## Important interpretation notes

- The dataset is a fictional educational Superstore USA dataset; it does not represent the Egyptian market.
- Return information is available at order level only. The project cannot reliably identify which product was returned or calculate return reasons, returned quantities, or financial value.
- Orders can contain multiple product lines and categories. Count orders distinctly (`order_id`) when calculating order KPIs; do not count fact rows as orders.
- The discount and profitability comparisons are descriptive and do not prove that discounts caused losses.
- The regional return comparison uses the return region from `fact_returns`; orders with sales lines in multiple regions can make regional order totals overlap.

## Dependencies

Python dependencies are listed in [`requirements.txt`](requirements.txt). The hosted app's system-level package list is in [`packages.txt`](packages.txt).
