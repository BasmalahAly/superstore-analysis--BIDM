"""Interactive Streamlit dashboard backed by the Superstore SQL Server warehouse."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

try:
    import pyodbc
except ImportError:  # The hosted SQLite snapshot does not need an ODBC driver.
    pyodbc = None

st.set_page_config(page_title="Superstore | Retail Intelligence", page_icon="🛍️", layout="wide")

NAVY, PANEL, PANEL2 = "#090D1A", "#17182B", "#20213A"
PURPLE, PINK, BLUE, CYAN, ORANGE, MAGENTA = "#B8A4D1", "#E9D5F4", "#2695F5", "#5BC0EB", "#F28C45", "#C238C8"
WHITE, MUTED, GRID = "#F7F7FB", "#9299B2", "#45475D"
PALETTE = [BLUE, PURPLE, ORANGE, MAGENTA, CYAN, "#6A63D8", "#EC6A9E"]
CATEGORY_COLORS = {
    "Technology": "#496B80",
    "Furniture": "#796B8D",
    "Office Supplies": "#4D6890",
}

st.markdown(f"""
<style>
.stApp {{background:{NAVY};color:{WHITE}}}
[data-testid="stSidebar"] {{background:{PANEL};border-right:1px solid #292A43}}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2 {{color:{PINK}}}
[data-testid="stSidebar"] label,[data-testid="stSidebar"] p {{color:#D9D5E4}}
h1,h2,h3 {{color:{PINK}}}
[data-testid="stMetric"] {{background:{PANEL};border:1px solid #55566D;border-radius:10px;padding:16px 20px;min-height:112px}}
[data-testid="stMetricLabel"] {{color:#C9C5D7}} [data-testid="stMetricValue"] {{color:{WHITE}}}
.eyebrow {{color:{PURPLE};font-size:.82rem;letter-spacing:.14em;text-transform:uppercase}}
.subtle {{color:{MUTED};font-size:.9rem}}
.stTabs [data-baseweb="tab"] {{color:{PURPLE}}}
.stTabs [aria-selected="true"] {{color:{WHITE};border-bottom-color:{BLUE}}}
div.stButton>button {{border:1px solid #77738E;border-radius:22px;color:{PINK};background:{PANEL}}}
div.stButton>button:hover {{border-color:{CYAN};color:{WHITE}}}
</style>""", unsafe_allow_html=True)


def themed(fig: go.Figure, height: int = 350, legend: bool = False) -> go.Figure:
    fig.update_layout(height=height, paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font=dict(color=WHITE, family="Arial, sans-serif", size=12),
        margin=dict(l=16, r=18, t=54 if legend else 48, b=82 if legend else 28),
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0, title_text=""), showlegend=legend,
        hoverlabel=dict(bgcolor=PANEL2, font_color=WHITE))
    if legend:
        fig.update_layout(title=dict(y=0.98, yanchor="top"))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig


def connection_string(server: str, database: str, driver: str) -> str:
    """Build attributes supported by the selected SQL Server ODBC driver."""
    value = f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes;"
    if driver in {"ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"}:
        value += "Encrypt=yes;TrustServerCertificate=yes;"
    return value


@st.cache_data(ttl=600, show_spinner="Connecting to the Superstore warehouse…")
def load_sales(server: str, database: str, driver: str) -> pd.DataFrame:
    if pyodbc is None:
        raise RuntimeError("pyodbc is required for the local SQL Server connection.")
    conn_str = connection_string(server, database, driver)
    query = """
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
    with pyodbc.connect(conn_str, timeout=12) as conn:
        data = pd.read_sql_query(query, conn)
    data["order_date"] = pd.to_datetime(data["order_date"])
    for col in ("sales", "profit", "discount", "shipping_cost"):
        data[col] = pd.to_numeric(data[col], errors="coerce")
    return data


DEPLOYMENT_DB = Path(__file__).parent / "data" / "deploy" / "superstore_dashboard.sqlite"


@st.cache_data(ttl=600, show_spinner="Loading the warehouse snapshot…")
def load_sqlite_snapshot(path: str) -> pd.DataFrame:
    with sqlite3.connect(path) as conn:
        data = pd.read_sql_query("SELECT * FROM dashboard_sales", conn)
    data["order_date"] = pd.to_datetime(data["order_date"])
    for col in ("sales", "profit", "discount", "shipping_cost"):
        data[col] = pd.to_numeric(data[col], errors="coerce")
    return data


def distinct_returned(frame: pd.DataFrame) -> int:
    return frame.loc[frame.is_returned.eq(1), "order_id"].nunique()


st.sidebar.markdown("<div class='eyebrow'>Retail intelligence</div>", unsafe_allow_html=True)
st.sidebar.title("🛍️ Superstore")
st.sidebar.caption("Sales · Profit · Returns")
configured_source = os.getenv("DASHBOARD_DATA_SOURCE", "").strip().lower()
try:
    configured_source = str(st.secrets.get("DASHBOARD_DATA_SOURCE", configured_source)).strip().lower()
except Exception:
    pass
if configured_source not in {"sqlserver", "sqlite"}:
    configured_source = "sqlite" if sys.platform.startswith("linux") and DEPLOYMENT_DB.exists() else "sqlserver"

if configured_source == "sqlite":
    st.sidebar.info("Data source: packaged warehouse snapshot")
else:
    installed_drivers = pyodbc.drivers() if pyodbc is not None else []
    driver_default = os.getenv("SQLSERVER_DRIVER") or next(
        (candidate for candidate in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server") if candidate in installed_drivers),
        "ODBC Driver 18 for SQL Server",
    )
    with st.sidebar.expander("Warehouse connection"):
        server = st.text_input("SQL Server", os.getenv("SQLSERVER_SERVER", "localhost"))
        database = st.text_input("Database", os.getenv("SQLSERVER_DATABASE", "superstore_dw"))
        if installed_drivers:
            driver = st.selectbox("ODBC driver", installed_drivers, index=installed_drivers.index(driver_default) if driver_default in installed_drivers else 0)
        else:
            driver = st.text_input("ODBC driver", driver_default)
        if st.button("Reconnect", use_container_width=True):
            load_sales.clear()
            st.rerun()

try:
    if configured_source == "sqlite":
        if not DEPLOYMENT_DB.exists():
            raise FileNotFoundError(f"Warehouse snapshot not found: {DEPLOYMENT_DB}")
        sales = load_sqlite_snapshot(str(DEPLOYMENT_DB))
    else:
        sales = load_sales(server, database, driver)
except Exception as exc:
    st.title("Superstore Business Dashboard")
    st.error("Could not load the warehouse data.")
    if configured_source == "sqlite":
        st.markdown("The packaged database snapshot is missing. Create it from the local `superstore_dw` warehouse using `python database/export_dashboard_snapshot.py`.")
    else:
        st.markdown("Check that SQL Server is running, `superstore_dw` is loaded, and the selected ODBC driver is installed. This app uses Windows Authentication.")
    with st.expander("Connection details"):
        st.code(str(exc))
    st.stop()

if sales.empty:
    st.warning("The warehouse returned no sales rows.")
    st.stop()

st.sidebar.markdown("---")
st.sidebar.subheader("Explore the data")
min_date, max_date = sales.order_date.min().date(), sales.order_date.max().date()
date_range = st.sidebar.date_input("Order date range", (min_date, max_date), min_value=min_date, max_value=max_date)
regions = st.sidebar.multiselect("Region", sorted(sales.region_name.dropna().unique()))
categories = st.sidebar.multiselect("Category", sorted(sales.category.dropna().unique()))
subcats = st.sidebar.multiselect("Sub-category", sorted(sales.sub_category.dropna().unique()))
segments = st.sidebar.multiselect("Customer segment", sorted(sales.segment.dropna().unique()))
products = st.sidebar.multiselect("Product", sorted(sales.product_name.dropna().unique()), placeholder="All products")

data = sales.copy()
if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_date, end_date = date_range
    data = data[data.order_date.dt.date.between(start_date, end_date)]
else:
    start_date = end_date = date_range
if categories: data = data[data.category.isin(categories)]
if subcats: data = data[data.sub_category.isin(subcats)]
if segments: data = data[data.segment.isin(segments)]
if products: data = data[data.product_name.isin(products)]
return_context = data.copy()
if regions:
    data = data[data.region_name.isin(regions)]
    return_context = return_context[return_context.return_region_name.isin(regions)]
if data.empty:
    st.title("Superstore Business Dashboard")
    st.info("No rows match these filters. Adjust the date range or selections in the sidebar.")
    st.stop()

orders = data.order_id.nunique()
returned_orders = distinct_returned(return_context)
total_sales, total_profit = data.sales.sum(), data.profit.sum()
margin = total_profit / total_sales * 100 if total_sales else 0
return_rate = returned_orders / orders * 100 if orders else 0
aov = total_sales / orders if orders else 0

source_label = "SQL Server warehouse" if configured_source == "sqlserver" else "warehouse database snapshot"
st.markdown(f"<div class='eyebrow'>Business intelligence · {source_label}</div>", unsafe_allow_html=True)
st.title("Retail Sales, Profit & Returns")
st.markdown(f"<div class='subtle'>{len(data):,} product lines · {orders:,} distinct orders · {start_date:%b %d, %Y} – {end_date:%b %d, %Y}</div>", unsafe_allow_html=True)
st.write("")
overview, sales_tab, returns_tab = st.tabs(["Overview", "Sales & Profit", "Returns"])

with overview:
    cols = st.columns(4)
    cols[0].metric("Total Sales", f"${total_sales:,.0f}")
    cols[1].metric("Total Profit", f"${total_profit:,.0f}")
    cols[2].metric("Profit Margin", f"{margin:.1f}%")
    cols[3].metric("Total Orders", f"{orders:,}")
    cols = st.columns(5)
    cols[0].metric("Average Order Value", f"${aov:,.2f}")
    cols[1].metric("Quantity Sold", f"{data.quantity.sum():,}")
    cols[2].metric("Returned Orders", f"{returned_orders:,}")
    cols[3].metric("Order Return Rate", f"{return_rate:.2f}%")
    cols[4].metric("Average Discount", f"{data.discount.mean():.1%}")

    left, right = st.columns([1.35, 1])
    with left:
        monthly = data.assign(month=data.order_date.dt.to_period("M").dt.to_timestamp()).groupby("month", as_index=False).agg(sales=("sales", "sum"), profit=("profit", "sum"))
        fig = px.area(monthly, x="month", y="sales", title="Sales momentum", color_discrete_sequence=[BLUE])
        fig.update_traces(line=dict(color=BLUE, width=2), fillcolor="rgba(38,149,245,.22)")
        fig.update_layout(xaxis_title="", yaxis_title="Sales ($)", hovermode="x unified")
        st.plotly_chart(themed(fig, 350), use_container_width=True)
    with right:
        mix = data.groupby(["category", "sub_category"], as_index=False).sales.sum()
        fig = px.treemap(mix, path=["category", "sub_category"], values="sales", color="category",
            color_discrete_map=CATEGORY_COLORS, title="Sales mix · category to sub-category")
        fig.update_traces(root_color=PANEL, textfont=dict(color=WHITE), marker=dict(line=dict(color=NAVY, width=2)))
        st.plotly_chart(themed(fig, 350), use_container_width=True)

    regional = data.groupby("region_name", as_index=False).agg(sales=("sales", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
    fig = px.scatter(regional, x="sales", y="profit", size="orders", color="region_name", color_discrete_sequence=PALETTE,
        hover_name="region_name", hover_data={"sales": ":$,.0f", "profit": ":$,.0f", "orders": True},
        title="Regional performance · bubble size represents orders")
    fig.add_hline(y=0, line_dash="dot", line_color=MUTED)
    fig.update_layout(xaxis_title="Sales ($)", yaxis_title="Profit ($)")
    st.plotly_chart(themed(fig, 340, True), use_container_width=True)

with sales_tab:
    left, right = st.columns(2)
    with left:
        profit_subcat = data.groupby("sub_category", as_index=False).profit.sum().sort_values("profit")
        fig = px.bar(profit_subcat, x="profit", y="sub_category", orientation="h", color="profit",
            color_continuous_scale=[[0, ORANGE], [.5, PANEL2], [1, BLUE]], title="Profit by sub-category · losses extend left")
        fig.add_vline(x=0, line_color=WHITE, line_width=1)
        fig.update_layout(xaxis_title="Profit ($)", yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(themed(fig, 470), use_container_width=True)
    with right:
        products_perf = data.groupby(["product_name", "category"], as_index=False).agg(sales=("sales", "sum"), profit=("profit", "sum"), discount=("discount", "mean"), quantity=("quantity", "sum"))
        fig = px.scatter(products_perf, x="discount", y="profit", size="sales", color="category", color_discrete_sequence=PALETTE,
            hover_name="product_name", hover_data={"sales": ":$,.0f", "profit": ":$,.0f", "discount": ":.0%", "quantity": True},
            title="Discount and profitability · each bubble is a product")
        fig.add_hline(y=0, line_dash="dot", line_color=MUTED)
        fig.update_layout(xaxis_title="Average discount", yaxis_title="Profit ($)", xaxis_tickformat=".0%")
        st.plotly_chart(themed(fig, 470, True), use_container_width=True)

    monthly = data.assign(month=data.order_date.dt.to_period("M").dt.to_timestamp()).groupby("month", as_index=False).agg(sales=("sales", "sum"), profit=("profit", "sum"))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=monthly.month, y=monthly.sales, name="Sales", mode="lines+markers", line=dict(color=BLUE, width=3), fill="tozeroy", fillcolor="rgba(38,149,245,.12)"))
    fig.add_trace(go.Scatter(x=monthly.month, y=monthly.profit, name="Profit", mode="lines+markers", line=dict(color=PURPLE, width=3), yaxis="y2"))
    fig.update_layout(title="Sales and profit through time", xaxis_title="", yaxis=dict(title="Sales ($)"), yaxis2=dict(title="Profit ($)", overlaying="y", side="right", showgrid=False))
    st.plotly_chart(themed(fig, 390, True), use_container_width=True)

    heatdata = data.assign(year=data.order_date.dt.year, month=data.order_date.dt.month_name().str[:3])
    month_order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    pivot = heatdata.groupby(["year", "month"]).sales.sum().unstack().reindex(columns=month_order)
    fig = px.imshow(pivot, aspect="auto", color_continuous_scale=[[0, PANEL2], [.55, BLUE], [1, MAGENTA]],
        title="Seasonality heatmap · sales by year and month", labels=dict(color="Sales ($)", x="Month", y="Year"))
    st.plotly_chart(themed(fig, 300), use_container_width=True)

with returns_tab:
    st.info("Returns are recorded by order ID only. Counts and rates are order-level; the warehouse has no return reasons, returned quantities, or returned product values.")
    left, right = st.columns(2)
    with left:
        region_total = data.groupby("region_name").order_id.nunique()
        region_returned = return_context[return_context.is_returned.eq(1)].groupby("return_region_name").order_id.nunique()
        region_rate = (region_returned.reindex(region_total.index, fill_value=0) / region_total * 100).rename("return_rate").reset_index()
        region_rate = region_rate.sort_values("return_rate")
        fig = px.bar(region_rate, x="return_rate", y="region_name", orientation="h", color="return_rate",
            color_continuous_scale=[[0, PURPLE], [1, MAGENTA]], text=region_rate.return_rate.map(lambda v: f"{v:.1f}%"), title="Order return rate by region")
        fig.update_layout(xaxis_title="Returned orders / total orders (%)", yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(themed(fig, 350), use_container_width=True)
    with right:
        monthly = return_context.assign(month=return_context.order_date.dt.to_period("M").dt.to_timestamp())
        returned_month = monthly[monthly.is_returned.eq(1)].groupby("month").order_id.nunique().rename("returned_orders").reset_index()
        fig = px.line(returned_month, x="month", y="returned_orders", markers=True, title="Returned orders by order month", color_discrete_sequence=[MAGENTA])
        fig.update_traces(line=dict(width=3), marker=dict(size=8))
        fig.update_layout(xaxis_title="", yaxis_title="Returned orders")
        st.plotly_chart(themed(fig, 350), use_container_width=True)

    st.markdown("##### Category return patterns")
    st.caption("A returned order can contain multiple categories. These order-level rates can overlap and do not identify which item was returned.")
    category_rows = []
    for category, group in data.groupby("category"):
        n_orders = group.order_id.nunique()
        selected_order_ids = set(group.order_id)
        returned_order_ids = set(return_context.loc[return_context.is_returned.eq(1), "order_id"])
        n_returned = len(selected_order_ids & returned_order_ids)
        category_rows.append({"category": category, "return_rate": 100 * n_returned / n_orders if n_orders else 0, "returned_orders": n_returned, "orders": n_orders})
    category_rates = pd.DataFrame(category_rows).sort_values("return_rate")
    fig = px.bar(category_rates, x="category", y="return_rate", color="category", color_discrete_sequence=PALETTE,
        text=category_rates.return_rate.map(lambda v: f"{v:.1f}%"), title="Share of orders containing each category that were returned")
    fig.update_layout(showlegend=False, xaxis_title="", yaxis_title="Order return rate (%)")
    st.plotly_chart(themed(fig, 330), use_container_width=True)

    returned_lines = return_context[return_context.is_returned.eq(1)].groupby("return_region_name", as_index=False).agg(returned_orders=("order_id", "nunique"), matching_sales_lines=("order_id", "size")).sort_values("returned_orders", ascending=False)
    st.markdown("##### Returned order summary")
    if returned_lines.empty:
        st.caption("No returned orders match the current filters.")
    else:
        st.dataframe(returned_lines, hide_index=True, use_container_width=True)

st.caption(f"Source: {source_label} · Revenue measures are at product-line grain; order counts use distinct IDs.")
