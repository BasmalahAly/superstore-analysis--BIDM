# Superstore Dashboard Results Report

## Executive summary

The `superstore_dw` warehouse contains **$2,297,200.86** in sales and **$286,397.02** in profit for 2012–2015, with an overall profit margin of **12.47%**. Annual sales and profit generally grew over the period. The clearest loss signals appear in a few sub-categories and in orders with larger discounts. The order return rate is **4.54%**. The returns data does not identify the returned products or the reasons for return.

## Scope and method

- Results come from the SQL Server tables in `superstore_dw`; the dashboard and this report do not use the raw data file.
- The analysis covers **9,994 sales lines** and **4,998 distinct orders** dated 2012–2015.
- Total quantity sold is **37,873 units**. Values are in USD, consistent with the fictional US educational dataset.
- Total profit is `SUM(profit)`. Profit margin is total profit divided by total sales. Average order value is total sales divided by distinct orders.
- Returned orders are counted from `fact_returns`: **227 orders**. Return rate is returned orders divided by distinct sales orders.
- The returns source records only an order ID. It does not provide return reasons, return dates, returned quantities, or returned financial values.

## Key performance indicators

| KPI | Result |
| --- | ---: |
| Total sales | $2,297,200.86 |
| Total profit | $286,397.02 |
| Profit margin | 12.47% |
| Distinct orders | 4,998 |
| Average order value | $459.62 |
| Quantity sold | 37,873 |
| Average discount per sales line | 15.62% |
| Returned orders | 227 |
| Order return rate | 4.54% |

## Key findings

### Sales and profit trend

| Year | Sales | Profit | Distinct orders |
| ---: | ---: | ---: | ---: |
| 2012 | $484,247.50 | $49,543.97 | 968 |
| 2013 | $470,532.51 | $61,618.60 | 1,035 |
| 2014 | $608,473.83 | $81,726.93 | 1,306 |
| 2015 | $733,947.02 | $93,507.51 | 1,689 |

Sales dipped slightly in 2013, then rose in 2014 and 2015. From 2012 to 2015, sales increased **51.56%** and profit increased **88.74%**.

### Category performance

| Category | Sales | Profit | Profit margin |
| --- | ---: | ---: | ---: |
| Technology | $836,154.03 | $145,454.95 | 17.40% |
| Office Supplies | $719,469.32 | $122,612.79 | 17.04% |
| Furniture | $741,577.51 | $18,329.28 | 2.47% |

Technology had the highest sales and profit. Furniture had similar sales to the other categories but a substantially lower margin.

### Highest and lowest profit sub-categories

| Sub-category | Profit |
| --- | ---: |
| Copiers | $55,617.82 |
| Phones | $44,515.73 |
| Accessories | $41,936.64 |
| Tables | **-$17,725.48** |
| Bookcases | **-$3,472.56** |
| Supplies | **-$1,213.17** |

Tables is the largest sub-category loss, followed by Bookcases. These totals reflect sales, discounts, and recorded shipping costs; the warehouse does not include a separate inventory cost measure.

### Discounts and profitability

| Discount band | Sales | Profit | Band margin |
| --- | ---: | ---: | ---: |
| No discount | $1,087,908.47 | $320,987.60 | 29.51% |
| Above 0% through 20% | $846,522.24 | $100,785.47 | 11.91% |
| Above 20% through 40% | $234,137.90 | **-$35,817.47** | **-15.30%** |
| Above 40% | $128,632.25 | **-$99,558.59** | **-77.40%** |

Higher discount bands have negative aggregate profit in this breakdown, while lower discount bands are profitable. This is a descriptive comparison, not proof that discounts alone caused the losses; product and order mix may also differ.

### Returns by region

| Region | Returned orders | Sales orders in region | Return rate |
| --- | ---: | ---: | ---: |
| Southern US | 44 | 822 | 5.35% |
| Eastern US | 69 | 1,401 | 4.93% |
| Western US | 71 | 1,611 | 4.41% |
| Central US | 43 | 1,175 | 3.66% |

Southern US had the highest regional return rate and Central US the lowest. The warehouse assigns returned orders to a region but does not identify the returned product or the reason for return, so this is an order-level geographic comparison.

The denominator counts distinct orders with sales lines in each region, while returned orders use the region stored in `fact_returns`. Eleven orders have sales lines across multiple regions, so regional order counts can overlap and may not sum to the overall order count.

## Recommendations

1. Review discounts and profitability by product and sub-category, with particular attention to discounts above 20% before making broad pricing changes.
2. Examine Furniture, especially Tables and Bookcases, to understand how discounts and shipping costs affect profit.
3. Compare return handling in Southern US and Central US. Collect return reasons and dates in future data to explain regional differences.
4. Use the dashboard's date and region filters to check whether these patterns hold across years and customer or product segments.

## Interpretation limits

- The dataset is a fictional educational case study of the US market; it does not describe the Egyptian market.
- The source lacks return reasons, dates, quantities, and values. The financial cost of returns and product-specific return rates cannot be determined reliably.
- An order can contain multiple categories. A returned order that contains a category does not establish that an item from that category was returned; category counts may overlap.
- The discount and profit comparisons are descriptive and do not establish causation.
