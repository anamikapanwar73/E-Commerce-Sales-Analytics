"""
export_for_powerbi.py — pulls data straight from MySQL (the same database
the website uses) and exports it as a Power BI-ready star schema:
  fact_sales.csv     — one row per order line item
  dim_customers.csv  — customer dimension
  dim_products.csv   — product dimension
  dim_date.csv        — calendar table for time intelligence (MoM, YoY, etc.)

Run this any time you want Power BI to see the latest data —
just re-run it, then click "Refresh" in Power BI Desktop.
"""
import os
import pandas as pd
import pymysql

DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "root",
    "password": "Anamika@123",   # same as webapp/app.py
    "database": "ecommerce_db",
    "port": 3306,
}

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

conn = pymysql.connect(**DB_CONFIG)

fact_sales = pd.read_sql("""
    SELECT
        oi.order_item_id, oi.order_id, o.order_date, o.customer_id,
        oi.product_id, o.channel, o.payment_method, o.status,
        oi.quantity, oi.unit_price, oi.discount_pct, oi.line_total
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
""", conn)

dim_customers = pd.read_sql("SELECT * FROM customers", conn)
dim_products = pd.read_sql("SELECT * FROM products", conn)
conn.close()

# Build a full calendar table covering the data's date range
min_date = pd.to_datetime(fact_sales["order_date"]).min()
max_date = pd.to_datetime(fact_sales["order_date"]).max()
dim_date = pd.DataFrame({"date": pd.date_range(min_date, max_date, freq="D")})
dim_date["date_key"] = dim_date["date"].dt.strftime("%Y-%m-%d")
dim_date["year"] = dim_date["date"].dt.year
dim_date["month"] = dim_date["date"].dt.month
dim_date["month_name"] = dim_date["date"].dt.strftime("%B")
dim_date["quarter"] = dim_date["date"].dt.quarter
dim_date["day_of_week"] = dim_date["date"].dt.strftime("%A")
dim_date["is_weekend"] = dim_date["date"].dt.dayofweek >= 5
dim_date = dim_date.drop(columns=["date"])

fact_sales.to_csv(os.path.join(OUT_DIR, "fact_sales.csv"), index=False)
dim_customers.to_csv(os.path.join(OUT_DIR, "dim_customers.csv"), index=False)
dim_products.to_csv(os.path.join(OUT_DIR, "dim_products.csv"), index=False)
dim_date.to_csv(os.path.join(OUT_DIR, "dim_date.csv"), index=False)

print("Exported for Power BI:")
print(f"  fact_sales.csv     -> {len(fact_sales)} rows")
print(f"  dim_customers.csv  -> {len(dim_customers)} rows")
print(f"  dim_products.csv   -> {len(dim_products)} rows")
print(f"  dim_date.csv       -> {len(dim_date)} rows")
