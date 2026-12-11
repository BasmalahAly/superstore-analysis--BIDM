/* =============================================================
   Stage 3 - OLAP Operations
   Project  : BIDM - Superstore Sales Analysis
   Database : superstore_dw (Microsoft SQL Server)
   Model    : Snowflake schema with fact constellation
              fact_sales   = 9,994 rows (one row per product line)
              fact_returns = 227 rows (one row per returned order)
              dimensions   = dim_date, dim_customer, dim_product,
                             dim_region, dim_geography, dim_ship_mode,
                             dim_order_priority
   Prepared : Nourhan Mostafa - Team 3
   -------------------------------------------------------------
   Five OLAP operations against the team data warehouse, in this
   order: Roll-Up, Drill-Down, Slice, Dice, Pivot.
   Each section is a comment block (what the operation means and
   why the query is that operation) followed by the query.
   Open this file in SSMS connected to superstore_dw and run it.
   ============================================================= */

USE [superstore_dw];
GO

/* -------------------------------------------------------------
   1. ROLL-UP
   What it is : Roll-up moves up one level of a hierarchy and
                replaces detailed numbers with their totals.
   Why this   : fact_sales holds one row per product line, and
                dim_date supplies year and quarter. GROUP BY
                ROLLUP(d.year, d.quarter) returns the quarterly
                totals, then a subtotal for each year, then one
                grand total for the whole period, so a single
                result set shows three levels of the time
                hierarchy.
   Result     : 21 rows (16 quarters + 4 yearly subtotals +
                1 grand total).
   ------------------------------------------------------------- */
SELECT d.year, d.quarter, SUM(f.sales) AS total_sales, SUM(f.profit) AS total_profit
FROM dbo.fact_sales AS f JOIN dbo.dim_date AS d ON d.date_key = f.order_date_key
GROUP BY ROLLUP(d.year, d.quarter) ORDER BY d.year, d.quarter;
GO

/* -------------------------------------------------------------
   2. DRILL-DOWN
   What it is : Drill-down is the opposite of roll-up: it goes
                from a general level to a more detailed one to
                show what the total is made of.
   Why this   : The product hierarchy in dim_product is
                category then sub_category. Grouping by both
                columns takes the same sales and profit measures
                one level below the category total, and ordering
                by sales descending puts the strongest
                sub-categories first inside each category.
   Result     : 17 rows (3 categories spread over 17
                sub-categories).
   ------------------------------------------------------------- */
SELECT p.category, p.sub_category, SUM(f.sales) AS total_sales, SUM(f.profit) AS total_profit
FROM dbo.fact_sales AS f JOIN dbo.dim_product AS p ON p.product_key = f.product_key
GROUP BY p.category, p.sub_category ORDER BY p.category, total_sales DESC;
GO

/* -------------------------------------------------------------
   3. SLICE
   What it is : A slice fixes one value on one dimension and
                returns the part of the cube that matches it.
   Why this   : The WHERE clause keeps a single member of
                dim_product (category = 'Technology') and drops
                every other category, then the result is grouped
                by year. One dimension is fixed, the rest of the
                cube is left whole, which is exactly a slice.
   Result     : 4 rows (one for each year, 2012 to 2015).
   ------------------------------------------------------------- */
SELECT d.year, SUM(f.sales) AS total_sales, SUM(f.profit) AS total_profit
FROM dbo.fact_sales AS f JOIN dbo.dim_product AS p ON p.product_key = f.product_key
JOIN dbo.dim_date AS d ON d.date_key = f.order_date_key
WHERE p.category = 'Technology' GROUP BY d.year ORDER BY d.year;
GO

/* -------------------------------------------------------------
   4. DICE
   What it is : A dice fixes values on more than one dimension
                at the same time and returns the small sub-cube
                they define.
   Why this   : Three dimensions are restricted together:
                product (two categories), region (two regions)
                and time (two years). The result is grouped by
                those same three dimensions, so it holds one
                cell for every combination inside the sub-cube.
   Result     : 8 rows (2 categories x 2 regions x 2 years).
   ------------------------------------------------------------- */
SELECT p.category, r.region_name, d.year, SUM(f.sales) AS total_sales, SUM(f.profit) AS total_profit
FROM dbo.fact_sales AS f JOIN dbo.dim_product AS p ON p.product_key = f.product_key
JOIN dbo.dim_region AS r ON r.region_key = f.region_key
JOIN dbo.dim_date AS d ON d.date_key = f.order_date_key
WHERE p.category IN ('Technology', 'Furniture') AND r.region_name IN ('Eastern US', 'Western US')
AND d.year BETWEEN 2014 AND 2015
GROUP BY p.category, r.region_name, d.year ORDER BY p.category, r.region_name, d.year;
GO

/* -------------------------------------------------------------
   5. PIVOT
   What it is : Pivot turns the values of one dimension from
                rows into columns, which makes a table easier to
                read and compare across that dimension.
   Why this   : The inner query returns the raw category, year
                and sales rows. PIVOT then rotates the four year
                values of dim_date into four columns and
                aggregates sales into them, so each row is a
                category and each column is a year.
   Result     : 3 rows (3 categories) and 4 year columns, a
                3 x 4 table.
   ------------------------------------------------------------- */
SELECT category, [2012], [2013], [2014], [2015]
FROM (SELECT p.category, d.year, f.sales FROM dbo.fact_sales AS f
      JOIN dbo.dim_product AS p ON p.product_key = f.product_key
      JOIN dbo.dim_date AS d ON d.date_key = f.order_date_key) AS src
PIVOT (SUM(sales) FOR year IN ([2012], [2013], [2014], [2015])) AS pvt
ORDER BY category;
GO
