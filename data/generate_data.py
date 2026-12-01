"""
generate_data.py — Generates a realistic synthetic e-commerce sales dataset.
Outputs: data/customers.csv, data/products.csv, data/orders.csv, data/order_items.csv
"""
import random
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

random.seed(42)
np.random.seed(42)

REGIONS = ["North", "South", "East", "West", "Central"]
COUNTRIES = ["USA", "UK", "India", "Canada", "Australia", "Germany"]
SEGMENTS = ["Consumer", "Corporate", "Small Business"]
N_CUSTOMERS = 1200

first_names = ["James","Mary","Robert","Patricia","John","Jennifer","Michael","Linda","David","Elizabeth",
               "William","Barbara","Richard","Susan","Joseph","Jessica","Thomas","Sarah","Charles","Karen",
               "Aarav","Isha","Rohan","Priya","Wei","Mei","Ahmed","Fatima","Carlos","Sofia"]
last_names = ["Smith","Johnson","Williams","Brown","Jones","Garcia","Miller","Davis","Rodriguez","Martinez",
              "Wilson","Anderson","Taylor","Thomas","Moore","Jackson","Martin","Lee","Perez","Thompson",
              "Sharma","Patel","Khan","Chen","Wang","Kim","Nguyen","Singh","Ali","Silva"]

customers = []
for cid in range(1, N_CUSTOMERS + 1):
    signup_date = datetime(2022, 1, 1) + timedelta(days=random.randint(0, 900))
    customers.append({
        "customer_id": f"CUST{cid:05d}",
        "customer_name": f"{random.choice(first_names)} {random.choice(last_names)}",
        "segment": random.choices(SEGMENTS, weights=[0.6, 0.25, 0.15])[0],
        "region": random.choice(REGIONS),
        "country": random.choices(COUNTRIES, weights=[0.35,0.15,0.2,0.1,0.1,0.1])[0],
        "signup_date": signup_date.strftime("%Y-%m-%d"),
    })
customers_df = pd.DataFrame(customers)

CATEGORY_DATA = {
    "Electronics": ["Wireless Earbuds", "Bluetooth Speaker", "Smartwatch", "Laptop Stand", "USB-C Hub",
                    "Power Bank", "Webcam", "Mechanical Keyboard", "Wireless Mouse", "Monitor"],
    "Clothing": ["Men's T-Shirt", "Women's Dress", "Denim Jeans", "Hoodie", "Running Shoes",
                 "Winter Jacket", "Formal Shirt", "Yoga Pants", "Baseball Cap", "Socks Pack"],
    "Home & Kitchen": ["Air Fryer", "Coffee Maker", "Blender", "Non-stick Pan Set", "Vacuum Cleaner",
                       "Bed Sheet Set", "Table Lamp", "Storage Bins", "Knife Set", "Cushion Cover"],
    "Beauty": ["Face Serum", "Sunscreen SPF50", "Shampoo", "Lipstick", "Perfume",
               "Hair Dryer", "Moisturizer", "Face Mask Pack", "Nail Polish Set", "Makeup Brush Set"],
    "Sports & Outdoors": ["Yoga Mat", "Dumbbell Set", "Cycling Helmet", "Camping Tent", "Water Bottle",
                          "Resistance Bands", "Running Shorts", "Backpack", "Fitness Tracker", "Football"],
    "Books": ["Fiction Novel", "Self-Help Book", "Cookbook", "Children's Story Book", "Business Book"],
    "Toys & Games": ["Building Blocks Set", "Puzzle 1000pc", "Remote Control Car", "Board Game", "Action Figure"],
}

products = []
pid = 1
for category, items in CATEGORY_DATA.items():
    for item in items:
        cost = round(random.uniform(5, 150), 2)
        margin = random.uniform(1.3, 2.8)
        price = round(cost * margin, 2)
        products.append({
            "product_id": f"PROD{pid:04d}", "product_name": item, "category": category,
            "unit_cost": cost, "unit_price": price,
        })
        pid += 1
products_df = pd.DataFrame(products)

PAYMENT_METHODS = ["Credit Card", "Debit Card", "PayPal", "UPI", "Cash on Delivery"]
CHANNELS = ["Website", "Mobile App", "Marketplace"]
STATUSES = ["Delivered", "Delivered", "Delivered", "Delivered", "Cancelled", "Returned"]
START_DATE = datetime(2023, 1, 1)
END_DATE = datetime(2024, 12, 31)
N_ORDERS = 8000

def random_date_with_seasonality(start, end):
    total_days = (end - start).days
    while True:
        d = start + timedelta(days=random.randint(0, total_days))
        weight = 2.2 if d.month in (11, 12) else (1.3 if d.month in (6, 7) else 1.0)
        if random.random() < weight / 2.5:
            return d

orders, order_items = [], []
customer_ids = customers_df["customer_id"].tolist()
product_records = products_df.to_dict("records")
customer_weights = np.random.pareto(2.0, len(customer_ids)) + 0.5

for oid in range(1, N_ORDERS + 1):
    order_date = random_date_with_seasonality(START_DATE, END_DATE)
    cust_id = random.choices(customer_ids, weights=customer_weights, k=1)[0]
    status = random.choice(STATUSES)
    channel = random.choices(CHANNELS, weights=[0.5, 0.35, 0.15])[0]
    payment = random.choice(PAYMENT_METHODS)
    n_items = random.choices([1, 2, 3, 4, 5], weights=[0.45, 0.25, 0.15, 0.1, 0.05])[0]
    chosen_products = random.sample(product_records, k=min(n_items, len(product_records)))
    order_total = 0
    for line_no, prod in enumerate(chosen_products, start=1):
        qty = random.choices([1, 2, 3], weights=[0.7, 0.22, 0.08])[0]
        unit_price = prod["unit_price"]
        discount_pct = random.choices([0, 0.05, 0.1, 0.15, 0.2], weights=[0.5, 0.2, 0.15, 0.1, 0.05])[0]
        line_total = round(qty * unit_price * (1 - discount_pct), 2)
        order_total += line_total
        order_items.append({
            "order_item_id": f"OI{oid:06d}{line_no}", "order_id": f"ORD{oid:06d}",
            "product_id": prod["product_id"], "quantity": qty, "unit_price": unit_price,
            "discount_pct": discount_pct, "line_total": line_total,
        })
    orders.append({
        "order_id": f"ORD{oid:06d}", "customer_id": cust_id,
        "order_date": order_date.strftime("%Y-%m-%d"), "channel": channel,
        "payment_method": payment, "status": status, "order_total": round(order_total, 2),
    })

orders_df = pd.DataFrame(orders)
order_items_df = pd.DataFrame(order_items)

customers_df.to_csv("/home/claude/final_project/data/customers.csv", index=False)
products_df.to_csv("/home/claude/final_project/data/products.csv", index=False)
orders_df.to_csv("/home/claude/final_project/data/orders.csv", index=False)
order_items_df.to_csv("/home/claude/final_project/data/order_items.csv", index=False)

print(f"customers: {len(customers_df)}, products: {len(products_df)}, orders: {len(orders_df)}, order_items: {len(order_items_df)}")
