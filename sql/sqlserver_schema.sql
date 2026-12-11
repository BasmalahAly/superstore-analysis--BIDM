-- Microsoft SQL Server schema for the Superstore warehouse.
-- Run in SSMS or with sqlcmd; importing this file recreates the warehouse tables.
IF DB_ID(N'superstore_dw') IS NULL
    EXEC(N'CREATE DATABASE [superstore_dw]');
GO
USE [superstore_dw];
GO
IF OBJECT_ID(N'dbo.fact_returns', N'U') IS NOT NULL DROP TABLE dbo.fact_returns;
IF OBJECT_ID(N'dbo.fact_sales', N'U') IS NOT NULL DROP TABLE dbo.fact_sales;
IF OBJECT_ID(N'dbo.dim_geography', N'U') IS NOT NULL DROP TABLE dbo.dim_geography;
IF OBJECT_ID(N'dbo.dim_order_priority', N'U') IS NOT NULL DROP TABLE dbo.dim_order_priority;
IF OBJECT_ID(N'dbo.dim_ship_mode', N'U') IS NOT NULL DROP TABLE dbo.dim_ship_mode;
IF OBJECT_ID(N'dbo.dim_region', N'U') IS NOT NULL DROP TABLE dbo.dim_region;
IF OBJECT_ID(N'dbo.dim_product', N'U') IS NOT NULL DROP TABLE dbo.dim_product;
IF OBJECT_ID(N'dbo.dim_customer', N'U') IS NOT NULL DROP TABLE dbo.dim_customer;
IF OBJECT_ID(N'dbo.dim_date', N'U') IS NOT NULL DROP TABLE dbo.dim_date;
GO
CREATE TABLE dbo.dim_date (
    date_key INT NOT NULL PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    [year] SMALLINT NOT NULL,
    quarter TINYINT NOT NULL,
    [month] TINYINT NOT NULL,
    month_name NVARCHAR(12) NOT NULL,
    [day] TINYINT NOT NULL,
    day_of_week NVARCHAR(12) NOT NULL,
    is_weekend BIT NOT NULL
);
CREATE TABLE dbo.dim_customer (
    customer_key INT NOT NULL PRIMARY KEY,
    customer_id NVARCHAR(32) NOT NULL UNIQUE,
    customer_base_id NVARCHAR(16) NOT NULL,
    customer_name NVARCHAR(120) NOT NULL,
    segment NVARCHAR(40) NOT NULL
);
CREATE INDEX ix_customer_base_id ON dbo.dim_customer(customer_base_id);
CREATE TABLE dbo.dim_product (
    product_key INT NOT NULL PRIMARY KEY,
    product_id NVARCHAR(32) NOT NULL UNIQUE,
    product_name NVARCHAR(400) NOT NULL,
    category NVARCHAR(80) NOT NULL,
    sub_category NVARCHAR(80) NOT NULL
);
CREATE TABLE dbo.dim_region (
    region_key INT NOT NULL PRIMARY KEY,
    region_name NVARCHAR(60) NOT NULL UNIQUE,
    regional_manager NVARCHAR(120) NULL
);
CREATE TABLE dbo.dim_geography (
    geography_key INT NOT NULL PRIMARY KEY,
    country NVARCHAR(80) NOT NULL,
    state NVARCHAR(120) NOT NULL,
    city NVARCHAR(160) NOT NULL,
    postal_code NVARCHAR(12) NULL,
    region_key INT NOT NULL,
    CONSTRAINT uq_geography UNIQUE (country,state,city,postal_code),
    CONSTRAINT fk_geography_region FOREIGN KEY (region_key) REFERENCES dbo.dim_region(region_key)
);
CREATE TABLE dbo.dim_ship_mode (
    ship_mode_key INT NOT NULL PRIMARY KEY,
    ship_mode NVARCHAR(60) NOT NULL UNIQUE
);
CREATE TABLE dbo.dim_order_priority (
    priority_key INT NOT NULL PRIMARY KEY,
    priority_name NVARCHAR(40) NOT NULL UNIQUE
);
CREATE TABLE dbo.fact_sales (
    sales_key BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    source_row_id BIGINT NOT NULL UNIQUE,
    order_id NVARCHAR(64) NOT NULL,
    order_date_key INT NOT NULL,
    ship_date_key INT NOT NULL,
    customer_key INT NOT NULL,
    product_key INT NOT NULL,
    geography_key INT NOT NULL,
    region_key INT NOT NULL,
    ship_mode_key INT NOT NULL,
    priority_key INT NOT NULL,
    sales DECIMAL(18,4) NOT NULL,
    quantity INT NOT NULL,
    discount DECIMAL(8,5) NOT NULL,
    profit DECIMAL(18,4) NOT NULL,
    shipping_cost DECIMAL(18,4) NOT NULL,
    is_returned BIT NOT NULL,
    CONSTRAINT fk_sales_order_date FOREIGN KEY (order_date_key) REFERENCES dbo.dim_date(date_key),
    CONSTRAINT fk_sales_ship_date FOREIGN KEY (ship_date_key) REFERENCES dbo.dim_date(date_key),
    CONSTRAINT fk_sales_customer FOREIGN KEY (customer_key) REFERENCES dbo.dim_customer(customer_key),
    CONSTRAINT fk_sales_product FOREIGN KEY (product_key) REFERENCES dbo.dim_product(product_key),
    CONSTRAINT fk_sales_geography FOREIGN KEY (geography_key) REFERENCES dbo.dim_geography(geography_key),
    CONSTRAINT fk_sales_region FOREIGN KEY (region_key) REFERENCES dbo.dim_region(region_key),
    CONSTRAINT fk_sales_ship_mode FOREIGN KEY (ship_mode_key) REFERENCES dbo.dim_ship_mode(ship_mode_key),
    CONSTRAINT fk_sales_priority FOREIGN KEY (priority_key) REFERENCES dbo.dim_order_priority(priority_key)
);
CREATE INDEX ix_sales_order_date ON dbo.fact_sales(order_date_key);
CREATE INDEX ix_sales_customer ON dbo.fact_sales(customer_key);
CREATE INDEX ix_sales_product ON dbo.fact_sales(product_key);
CREATE INDEX ix_sales_region ON dbo.fact_sales(region_key);
CREATE TABLE dbo.fact_returns (
    return_key BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
    order_id NVARCHAR(64) NOT NULL UNIQUE,
    source_region NVARCHAR(60) NOT NULL,
    region_key INT NOT NULL,
    return_count TINYINT NOT NULL DEFAULT 1,
    CONSTRAINT fk_returns_region FOREIGN KEY (region_key) REFERENCES dbo.dim_region(region_key)
);
CREATE INDEX ix_returns_region ON dbo.fact_returns(region_key);
GO
