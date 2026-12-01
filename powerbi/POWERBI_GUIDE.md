# Connecting This Project to Power BI

## Option A — Export CSVs (simplest)
1. Run `python export_for_powerbi.py` (edit `DB_CONFIG` password first if needed).
   This creates 4 CSVs in this folder from your live MySQL data.
2. Open Power BI Desktop → Get Data → Text/CSV → import all 4 files.
3. Go to Model view and create these relationships:
   - `fact_sales[customer_id]` → `dim_customers[customer_id]`
   - `fact_sales[product_id]` → `dim_products[product_id]`
   - `fact_sales[order_date]` → `dim_date[date_key]`
4. Select `dim_date` → Table tools → Mark as Date Table → pick `date_key`
   (convert its type to Date first).

## Option B — Connect Power BI directly to MySQL (live, no CSVs)
1. Install the free "MySQL Connector/NET" (needed by Power BI to talk to MySQL).
2. In Power BI Desktop: Get Data → More → Database → MySQL database.
3. Server: `127.0.0.1:3306`, Database: `ecommerce_db`.
4. Pick the tables: `customers`, `products`, `orders`, `order_items`.
5. Set up the same relationships as above between the 4 tables directly.
6. Click **Refresh** any time to pull the latest data — no export step needed.

## DAX measures to add
Modeling → New Table → name it `Measures`, then add:

```
Total Revenue = SUM(fact_sales[line_total])

Total Orders = DISTINCTCOUNT(fact_sales[order_id])

Avg Order Value = DIVIDE([Total Revenue], [Total Orders])

Total Profit =
SUMX(
    fact_sales,
    (fact_sales[unit_price] - RELATED(dim_products[unit_cost])) * fact_sales[quantity] * (1 - fact_sales[discount_pct])
)

Revenue MoM % =
VAR Curr = [Total Revenue]
VAR Prev = CALCULATE([Total Revenue], DATEADD(dim_date[date_key], -1, MONTH))
RETURN DIVIDE(Curr - Prev, Prev)
```

## Suggested dashboard pages
- **Overview** — KPI cards (Revenue, Orders, AOV, Profit), monthly trend line, category bar chart
- **Products** — top products table, category treemap
- **Customers** — top customers by lifetime value, segment breakdown
- **Regions** — map or bar chart by region, channel comparison
