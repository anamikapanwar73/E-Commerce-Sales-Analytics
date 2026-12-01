"""
app.py — E-Commerce Sales Analytics dashboard (Final Year Project version)

Everything in ONE file: MySQL connection, table creation, CSV data loading,
login authentication, data upload, and all dashboard API endpoints.

============================== SETUP ==============================
1. Install requirements:
     pip install flask flask-login pymysql pandas openpyxl

2. Make sure MySQL is running (password is set in DB_CONFIG below).

3. The database ecommerce_db is created automatically on first run.

4. Folder layout expected:
        project/
          data/*.csv
          webapp/app.py   <-- this file
          webapp/templates/

5. Run:
     python app.py
   First run auto-creates tables, loads the CSVs, and creates a default
   admin login:  username = admin   password = admin123
   Then open http://127.0.0.1:5000
=====================================================================
"""
import os
import io
import re
import hashlib
import pandas as pd
import pymysql
from flask import Flask, jsonify, request, render_template, g, redirect, url_for, flash, session
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user, login_required, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------
# 1. CONFIG — edit these to match your MySQL setup
# ---------------------------------------------------------------
DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "root",
    "password": "Anamika@123",   # <-- your MySQL/HeidiSQL password
    "database": "ecommerce_db",
    "port": 3306,
}
SECRET_KEY = "change-this-to-something-random"
DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASS = "admin123"
ALLOWED_UPLOAD_EXT = {"csv", "xlsx", "xls", "json"}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)


class User(UserMixin):
    def __init__(self, id, username):
        self.id = id
        self.username = username


@login_manager.user_loader
def load_user(user_id):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, username FROM admin_users WHERE id = %s", (user_id,))
    row = cur.fetchone()
    return User(row["id"], row["username"]) if row else None


# ---------------------------------------------------------------
# 2. DATABASE CONNECTION (per-request, closed automatically)
# ---------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = pymysql.connect(
            host=DB_CONFIG["host"], user=DB_CONFIG["user"], password=DB_CONFIG["password"],
            database=DB_CONFIG["database"], port=DB_CONFIG["port"],
            cursorclass=pymysql.cursors.DictCursor, autocommit=True,
        )
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ---------------------------------------------------------------
# 3. TABLE CREATION + CSV DATA LOAD (runs once, on startup)
# ---------------------------------------------------------------
def init_db_and_load_data():
    # create the database automatically if it does not exist yet
    boot = pymysql.connect(host=DB_CONFIG["host"], user=DB_CONFIG["user"],
                           password=DB_CONFIG["password"], port=DB_CONFIG["port"], autocommit=True)
    boot.cursor().execute("CREATE DATABASE IF NOT EXISTS `%s`" % DB_CONFIG["database"])
    boot.close()
    conn = pymysql.connect(
        host=DB_CONFIG["host"], user=DB_CONFIG["user"], password=DB_CONFIG["password"],
        database=DB_CONFIG["database"], port=DB_CONFIG["port"], autocommit=True,
    )
    cur = conn.cursor()

    cur.execute("""CREATE TABLE IF NOT EXISTS customers (
        customer_id VARCHAR(20) PRIMARY KEY, customer_name VARCHAR(100), segment VARCHAR(30),
        region VARCHAR(30), country VARCHAR(30), signup_date DATE)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS products (
        product_id VARCHAR(20) PRIMARY KEY, product_name VARCHAR(100), category VARCHAR(50),
        unit_cost DECIMAL(10,2), unit_price DECIMAL(10,2))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS orders (
        order_id VARCHAR(20) PRIMARY KEY, customer_id VARCHAR(20), order_date DATE,
        channel VARCHAR(30), payment_method VARCHAR(30), status VARCHAR(20),
        order_total DECIMAL(10,2), INDEX(customer_id), INDEX(order_date))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS order_items (
        order_item_id VARCHAR(30) PRIMARY KEY, order_id VARCHAR(20), product_id VARCHAR(20),
        quantity INT, unit_price DECIMAL(10,2), discount_pct DECIMAL(5,2),
        line_total DECIMAL(10,2), INDEX(order_id), INDEX(product_id))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS admin_users (
        id INT AUTO_INCREMENT PRIMARY KEY, username VARCHAR(50) UNIQUE, password_hash VARCHAR(255))""")

    # Seed default admin login if none exists
    cur.execute("SELECT COUNT(*) AS n FROM admin_users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO admin_users (username, password_hash) VALUES (%s, %s)",
            (DEFAULT_ADMIN_USER, generate_password_hash(DEFAULT_ADMIN_PASS)),
        )
        print(f"Created default admin login -> username: {DEFAULT_ADMIN_USER}  password: {DEFAULT_ADMIN_PASS}")

    # Load CSVs only if tables are empty (safe to re-run)
    cur.execute("SELECT COUNT(*) AS n FROM customers")
    if cur.fetchone()[0] == 0:
        print("Loading CSV data into MySQL (first run)...")

        def load_csv(filename, table, columns):
            path = os.path.join(DATA_DIR, filename)
            if not os.path.exists(path):
                print(f"  (skipping {filename} — not found)")
                return
            df = pd.read_csv(path)
            df = df[columns].where(pd.notnull(df[columns]), None)
            placeholders = ", ".join(["%s"] * len(columns))
            sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
            cur.executemany(sql, df.values.tolist())
            print(f"  {table}: {len(df)} rows loaded")

        load_csv("customers.csv", "customers",
                  ["customer_id", "customer_name", "segment", "region", "country", "signup_date"])
        load_csv("products.csv", "products",
                  ["product_id", "product_name", "category", "unit_cost", "unit_price"])
        load_csv("orders.csv", "orders",
                  ["order_id", "customer_id", "order_date", "channel", "payment_method", "status", "order_total"])
        load_csv("order_items.csv", "order_items",
                  ["order_item_id", "order_id", "product_id", "quantity", "unit_price", "discount_pct", "line_total"])
        print("Data load complete.")
    else:
        print("Tables already have data — skipping CSV load.")

    cur.close()
    conn.close()


# ---------------------------------------------------------------
# 4. FILTER HELPER
# ---------------------------------------------------------------
def build_filters():
    clauses = ["o.status = 'Delivered'"]
    params = []
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    region = request.args.get("region")
    category = request.args.get("category")
    channel = request.args.get("channel")
    if start_date:
        clauses.append("o.order_date >= %s"); params.append(start_date)
    if end_date:
        clauses.append("o.order_date <= %s"); params.append(end_date)
    if region:
        clauses.append("c.region = %s"); params.append(region)
    if channel:
        clauses.append("o.channel = %s"); params.append(channel)
    return clauses, params, category


# ---------------------------------------------------------------
# 5. AUTH ROUTES
# ---------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT id, username, password_hash FROM admin_users WHERE username = %s", (username,))
        row = cur.fetchone()
        if row and check_password_hash(row["password_hash"], password):
            login_user(User(row["id"], row["username"]))
            return redirect(url_for("index"))
        flash("Invalid username or password")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ---------------------------------------------------------------
# 6. DASHBOARD PAGE
# ---------------------------------------------------------------
@app.route("/")
@login_required
def index():
    return render_template("index.html", username=current_user.username)


# ---------------------------------------------------------------
# 7. DATA UPLOAD PAGE — supports CSV, Excel, JSON file upload,
#    and manual single-record entry (no file needed)
# ---------------------------------------------------------------
TABLE_COLUMNS = {
    "customers": ["customer_id", "customer_name", "segment", "region", "country", "signup_date"],
    "products": ["product_id", "product_name", "category", "unit_cost", "unit_price"],
    "orders": ["order_id", "customer_id", "order_date", "channel", "payment_method", "status", "order_total"],
    "order_items": ["order_item_id", "order_id", "product_id", "quantity", "unit_price", "discount_pct", "line_total"],
}


def read_uploaded_file(path, ext):
    """Reads a CSV, Excel (.xlsx/.xls), or JSON file into a DataFrame."""
    if ext == "csv":
        return pd.read_csv(path)
    elif ext in ("xlsx", "xls"):
        return pd.read_excel(path)
    elif ext == "json":
        return pd.read_json(path)
    raise ValueError(f"Unsupported file type: {ext}")


def upsert_rows(table, columns, rows):
    """Inserts rows into `table`; updates on duplicate primary key."""
    placeholders = ", ".join(["%s"] * len(columns))
    update_clause = ", ".join([f"{c}=VALUES({c})" for c in columns])
    sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
           f"ON DUPLICATE KEY UPDATE {update_clause}")
    db = get_db()
    cur = db.cursor()
    cur.executemany(sql, rows)
    return cur.rowcount


# ---- smart column matching: "Order ID", "order id", "OrderID" all work ----
COLUMN_SYNONYMS = {
    "orderid": "order_id", "order_no": "order_id", "order_number": "order_id", "invoice": "order_id",
    "invoice_no": "order_id", "invoiceno": "order_id",
    "date": "order_date", "orderdate": "order_date", "order_dt": "order_date", "invoice_date": "order_date",
    "customer": "customer_name", "customername": "customer_name", "client": "customer_name",
    "customerid": "customer_id", "cust_id": "customer_id",
    "product": "product_name", "productname": "product_name", "item": "product_name", "item_name": "product_name",
    "productid": "product_id", "sku": "product_id",
    "qty": "quantity", "units": "quantity", "units_sold": "quantity",
    "price": "unit_price", "unitprice": "unit_price", "selling_price": "unit_price", "rate": "unit_price",
    "cost": "unit_cost", "unitcost": "unit_cost",
    "discount": "discount_pct", "discount_percent": "discount_pct",
    "sales": "line_total", "amount": "line_total", "total": "line_total", "revenue": "line_total",
    "state": "region", "zone": "region", "area": "region",
    "payment": "payment_method", "paymentmethod": "payment_method", "payment_mode": "payment_method",
    "sales_channel": "channel", "order_status": "status",
    "product_category": "category", "categoryname": "category",
}


def normalize_columns(df):
    """lower-case, spaces/dashes -> underscore, then map common synonyms."""
    new = []
    for c in df.columns:
        k = str(c).strip().lower().replace(" ", "_").replace("-", "_")
        new.append(COLUMN_SYNONYMS.get(k, k))
    df = df.copy()
    df.columns = new
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    return df.dropna(how="all")


def _guess_dayfirst(series):
    """15/02/2025 -> day first.  02/15/2025 -> month first.  Unclear (04/01/2025) -> day first (Indian style)."""
    pat = re.compile(r"^\s*(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})")
    day_first_proof = month_first_proof = 0
    for v in series.dropna().astype(str).head(2000):
        m = pat.match(v)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            if x > 12:
                day_first_proof += 1
            elif y > 12:
                month_first_proof += 1
    return month_first_proof <= day_first_proof


def clean_dates(df):
    for c in df.columns:
        if c.endswith("_date"):
            if pd.api.types.is_datetime64_any_dtype(df[c]):
                df[c] = df[c].dt.strftime("%Y-%m-%d")
                continue
            dayfirst = _guess_dayfirst(df[c])
            txt = df[c].astype(str)
            iso = txt.str.match(r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}")      # 2025-01-03 is never ambiguous
            parsed = pd.to_datetime(txt.where(iso), errors="coerce", format="mixed", dayfirst=False)
            other = pd.to_datetime(txt.where(~iso & df[c].notna()), errors="coerce", format="mixed", dayfirst=dayfirst)
            df[c] = parsed.fillna(other).dt.strftime("%Y-%m-%d")
    return df


def _short_id(prefix, text):
    return prefix + hashlib.md5(str(text).strip().lower().encode()).hexdigest()[:8].upper()


NUM_COLS = ["quantity", "unit_price", "unit_cost", "discount_pct", "line_total"]

# keywords used to AUTO-DETECT columns in any file (checked in this order; a column is used once)
AUTO_KEYWORDS = [
    ("unit_cost", ["unit_cost", "cost_price", "cogs", "purchase_price", "cost"]),
    ("discount_pct", ["discount"]),
    ("quantity", ["quantity", "qty", "units", "pieces", "count"]),
    ("unit_price", ["unit_price", "selling_price", "price", "mrp", "rate"]),
    ("line_total", ["line_total", "total_sales", "sales_amount", "amount", "revenue", "sales", "total"]),
    ("order_date", ["order_date", "purchase_date", "date", "purchased", "ordered_on", "timestamp"]),
    ("order_id", ["order_id", "orderid", "order_no", "order_number", "invoice", "transaction", "txn", "receipt", "bill"]),
    ("customer_id", ["customer_id", "cust_id", "customerid", "client_id", "user_id"]),
    ("customer_name", ["customer_name", "customer", "client", "buyer", "cust"]),
    ("product_id", ["product_id", "sku", "item_id", "product_code", "item_code"]),
    ("product_name", ["product_name", "product", "item_name", "item", "description", "title"]),
    ("category", ["category", "department", "dept", "product_type"]),
    ("region", ["region", "state", "zone", "area", "city", "province", "location"]),
    ("channel", ["channel", "platform", "source", "medium"]),
    ("status", ["status"]),
    ("payment_method", ["payment", "pay_mode"]),
]


def _key(c):
    return re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_")


def auto_map(columns):
    """Detect which column of an arbitrary file means what. Returns {target: source_column}."""
    cols = [(c, _key(c)) for c in columns]
    mapping, used = {}, set()
    for target, words in AUTO_KEYWORDS:
        hit = next((c for c, k in cols if c not in used and COLUMN_SYNONYMS.get(k, k) == target), None)
        if hit is None:
            for w in words:
                hit = next((c for c, k in cols if c not in used and w in k), None)
                if hit is not None:
                    break
        if hit is not None:
            mapping[target] = hit
            used.add(hit)
    return mapping


def _to_number(series):
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = series.astype(str).str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _status(v):
    v = str(v).strip().lower()
    if "cancel" in v:
        return "Cancelled"
    if "return" in v or "refund" in v:
        return "Returned"
    if v in ("delivered", "complete", "completed", "shipped", "paid", "success", "successful", "done", "closed"):
        return "Delivered"
    return v.title() if v else "Delivered"


def clean_and_import_sales(df, report=None):
    """Cleans one flat sales table (any source) and splits it into customers/products/orders/order_items.
    Returns (counts, report_lines)."""
    report = report if report is not None else []
    df = df.copy().reset_index(drop=True)
    if "order_date" not in df.columns:
        raise ValueError("No order date column found. Please include a date column.")
    if "unit_price" not in df.columns and "line_total" not in df.columns:
        raise ValueError("No price or sales-amount column found.")
    rows_in = len(df)

    # 1. tidy text: trim spaces, collapse double spaces, blanks -> missing
    for c in df.columns:
        if c in NUM_COLS or c.endswith("_date") or pd.api.types.is_datetime64_any_dtype(df[c]):
            continue
        t = df[c].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
        df[c] = t.where(~t.str.lower().isin(["", "nan", "none", "nat", "null"]) & df[c].notna(), None)

    # 2. numbers: remove currency symbols/commas  (Rs 1,200 -> 1200)
    for c in NUM_COLS:
        if c in df.columns:
            df[c] = _to_number(df[c])
    df = clean_dates(df)

    # 3. remove exact duplicate rows
    n_dup = int(df.duplicated().sum())
    if n_dup:
        df = df.drop_duplicates().reset_index(drop=True)
        report.append(f"Removed {n_dup} duplicate row(s).")

    # 4. fill missing columns with sensible defaults
    if "quantity" not in df.columns:
        df["quantity"] = 1
        report.append("No quantity column found: assumed 1 unit per row.")
    if "unit_price" not in df.columns:
        df["unit_price"] = (df["line_total"] / df["quantity"]).round(2)
        report.append("No unit price column found: calculated from sales amount / quantity.")

    # 5. drop invalid rows
    before = len(df)
    df = df.dropna(subset=["order_date", "quantity", "unit_price"])
    df = df[(df["quantity"] > 0) & (df["unit_price"] > 0)].copy()
    if before - len(df):
        report.append(f"Dropped {before - len(df)} row(s) with missing/invalid date, quantity or price.")
    if df.empty:
        raise ValueError("No valid rows left after cleaning. Check the date, quantity and price columns.")

    def txt(name, default, fmt=None):
        if name not in df.columns:
            df[name] = default
        df[name] = df[name].fillna(default)
        if fmt:
            df[name] = df[name].astype(str).str.title()
        return df[name]

    txt("region", "Unknown", True); txt("country", "Unknown", True); txt("segment", "Consumer", True)
    txt("channel", "Website", True); txt("payment_method", "Card", True)
    txt("category", "Uncategorized", True)
    txt("status", "Delivered")
    df["status"] = df["status"].map(_status)

    if "customer_name" not in df.columns:
        df["customer_name"] = df["customer_id"] if "customer_id" in df.columns else None
    df["customer_name"] = df["customer_name"].fillna("Unknown Customer")
    if "product_name" not in df.columns:
        df["product_name"] = df["product_id"] if "product_id" in df.columns else None
    df["product_name"] = df["product_name"].fillna("Unknown Product")
    if "customer_id" not in df.columns:
        df["customer_id"] = df["customer_name"].map(lambda x: _short_id("CU", x))
    if "product_id" not in df.columns:
        df["product_id"] = df["product_name"].map(lambda x: _short_id("PR", x))
    df["customer_id"] = df["customer_id"].fillna("").astype(str).str[:20]
    df["product_id"] = df["product_id"].fillna("").astype(str).str[:20]

    if "order_id" not in df.columns:
        df["order_id"] = None
        report.append("No order id column found: every row treated as its own order.")
    missing_id = df["order_id"].isna()
    df.loc[missing_id, "order_id"] = ["ROW" + str(i + 1) for i in df.index[missing_id]]
    df["order_id"] = df["order_id"].astype(str).str[:20]

    if "unit_cost" not in df.columns or df["unit_cost"].isna().all():
        df["unit_cost"] = (df["unit_price"] * 0.7).round(2)
        report.append("No cost column found: profit is estimated assuming cost = 70% of price.")
    df["unit_cost"] = df["unit_cost"].fillna(df["unit_price"] * 0.7)
    df["discount_pct"] = df["discount_pct"].fillna(0) if "discount_pct" in df.columns else 0
    df["line_total"] = (df["quantity"] * df["unit_price"] * (1 - df["discount_pct"] / 100)).round(2)
    df["order_item_id"] = df["order_id"] + "-" + (df.groupby("order_id").cumcount() + 1).astype(str)

    customers = df.drop_duplicates("customer_id").assign(signup_date=lambda d: d["order_date"])
    products = df.drop_duplicates("product_id")
    orders = (df.groupby("order_id", as_index=False)
                .agg(customer_id=("customer_id", "first"), order_date=("order_date", "first"),
                     channel=("channel", "first"), payment_method=("payment_method", "first"),
                     status=("status", "first"), order_total=("line_total", "sum")))
    orders["order_total"] = orders["order_total"].round(2)

    for table, frame in (("customers", customers), ("products", products),
                         ("orders", orders), ("order_items", df)):
        cols = TABLE_COLUMNS[table]
        upsert_rows(table, cols, frame[cols].astype(object).where(frame[cols].notna(), None).values.tolist())
    counts = dict(rows=len(df), orders=len(orders), customers=len(customers), products=len(products), read=rows_in)
    return counts, report


def read_any(filename, data):
    """Reads CSV / Excel (ALL sheets) / JSON from bytes. Returns {sheet_label: DataFrame}."""
    ext = filename.rsplit(".", 1)[-1].lower()
    bio = io.BytesIO(data)
    if ext == "csv":
        for enc in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                bio.seek(0)
                return {"": pd.read_csv(bio, encoding=enc)}
            except UnicodeDecodeError:
                continue
    if ext in ("xlsx", "xls"):
        return pd.read_excel(bio, sheet_name=None)
    if ext == "json":
        return {"": pd.read_json(bio)}
    return {}


def import_many(sources, replace):
    """sources = list of (label, DataFrame). Auto-detects columns in each, merges, cleans, imports."""
    report, frames = [], []
    for label, raw in sources:
        raw = raw.dropna(how="all")
        raw.columns = [str(c) for c in raw.columns]
        m = auto_map(raw.columns)
        has_price = "unit_price" in m or "line_total" in m
        if raw.empty or "order_date" not in m or not has_price:
            found = ", ".join(raw.columns[:8])
            report.append(f"SKIPPED  {label}: could not find a date and a price/amount column (columns: {found}).")
            continue
        part = pd.DataFrame({t: raw[c] for t, c in m.items()})
        frames.append(part)
        report.append(f"OK       {label}: {len(raw)} rows, detected {len(m)} columns.")
    if not frames:
        raise ValueError("None of the files/sheets looked like sales data (need at least a date and a price column).\n"
                         + "\n".join(report))
    merged = pd.concat(frames, ignore_index=True)
    if replace:
        cur = get_db().cursor()
        for t in ("order_items", "orders", "products", "customers"):
            cur.execute(f"DELETE FROM {t}")
    counts, report = clean_and_import_sales(merged, report)
    return counts, report


@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        mode = request.form.get("mode")

        # ---------------- Option M: MANY files / folders / sheets at once ----------------
        if mode == "multi":
            uploads = request.files.getlist("files") + request.files.getlist("folder")
            sources, ignored = [], 0
            for f in uploads:
                name = os.path.basename((f.filename or "").replace("\\", "/"))
                if not name:
                    continue
                if name.rsplit(".", 1)[-1].lower() not in ALLOWED_UPLOAD_EXT or name.startswith("~$"):
                    ignored += 1
                    continue
                try:
                    for sheet, d in read_any(name, f.read()).items():
                        sources.append((f"{name}" + (f" / {sheet}" if sheet else ""), d))
                except Exception as e:
                    sources.append((f"{name} (unreadable: {e})", pd.DataFrame()))
            if not sources:
                flash("Please choose at least one .csv / .xlsx / .xls / .json file or a folder.")
                return redirect(url_for("upload"))
            try:
                counts, report = import_many(sources, request.form.get("replace") == "yes")
            except Exception as e:
                flash(f"Import failed: {e}")
                return redirect(url_for("upload"))
            if ignored:
                report.append(f"Ignored {ignored} file(s) that are not csv/xlsx/xls/json.")
            session["report"] = report
            session["counts"] = counts
            return redirect(url_for("insights_page"))

        # ---------------- Option A: file upload (CSV / Excel / JSON) ----------------
        if mode == "file":
            table = request.form.get("table")
            file = request.files.get("data_file")

            if table not in TABLE_COLUMNS and table != "sales":
                flash("Please choose a valid table.")
                return redirect(url_for("upload"))
            if not file or file.filename == "":
                flash("Please choose a file.")
                return redirect(url_for("upload"))

            ext = file.filename.rsplit(".", 1)[-1].lower()
            if ext not in ALLOWED_UPLOAD_EXT:
                flash("Only .csv, .xlsx, .xls, or .json files are supported.")
                return redirect(url_for("upload"))

            os.makedirs(UPLOAD_DIR, exist_ok=True)
            save_path = os.path.join(UPLOAD_DIR, secure_filename(file.filename))
            file.save(save_path)

            try:
                if table == "sales":
                    # any file with any column names: let the user map their columns first
                    return redirect(url_for("map_columns", fname=os.path.basename(save_path)))
                df = normalize_columns(read_uploaded_file(save_path, ext))

                columns = TABLE_COLUMNS[table]
                missing = [c for c in columns if c not in df.columns]
                if missing:
                    flash(f"Missing columns for '{table}': {', '.join(missing)}. "
                          f"Found in your file: {', '.join(df.columns)}. "
                          f"Tip: use the 'Sales sheet' option for a normal single-sheet sales file.")
                    return redirect(url_for("upload"))

                df = clean_dates(df)
                df = df[columns].astype(object).where(df[columns].notna(), None)
                upsert_rows(table, columns, df.values.tolist())
                flash(f"Success — {len(df)} rows uploaded into '{table}' from {ext.upper()} file.")
            except Exception as e:
                flash(f"Upload failed: {e}")

            return redirect(url_for("upload"))

        # ---------------- Option B: manual single-record entry ----------------
        elif mode == "manual":
            table = request.form.get("manual_table")
            if table not in TABLE_COLUMNS:
                flash("Please choose a valid table.")
                return redirect(url_for("upload"))

            columns = TABLE_COLUMNS[table]
            values = [request.form.get(f"field_{c}") or None for c in columns]

            try:
                upsert_rows(table, columns, [values])
                flash(f"Success — 1 record added to '{table}' manually.")
            except Exception as e:
                flash(f"Insert failed: {e}")

            return redirect(url_for("upload"))

        # ---------------- Option C: import a .sql file directly ----------------
        elif mode == "sql":
            file = request.files.get("sql_file")
            if not file or file.filename == "":
                flash("Please choose a .sql file.")
                return redirect(url_for("upload"))
            if not file.filename.lower().endswith(".sql"):
                flash("Only .sql files are supported for SQL import.")
                return redirect(url_for("upload"))

            os.makedirs(UPLOAD_DIR, exist_ok=True)
            save_path = os.path.join(UPLOAD_DIR, secure_filename(file.filename))
            file.save(save_path)

            try:
                with open(save_path, "r", encoding="utf-8") as f:
                    sql_script = f.read()
                statements = [s.strip() for s in sql_script.split(";") if s.strip()]
                db = get_db()
                cur = db.cursor()
                executed = 0
                for stmt in statements:
                    cur.execute(stmt)
                    executed += 1
                flash(f"Success — {executed} SQL statement(s) executed from '{file.filename}'.")
            except Exception as e:
                flash(f"SQL import failed: {e}")

            return redirect(url_for("upload"))

    return render_template("upload.html", tables=list(TABLE_COLUMNS.keys()),
                            file_tables=["sales"] + list(TABLE_COLUMNS.keys()),
                            table_columns=TABLE_COLUMNS, username=current_user.username)


# ---------------------------------------------------------------
# 8. API ENDPOINTS (all protected)
# ---------------------------------------------------------------
@app.route("/api/filters")
@login_required
def api_filters():
    db = get_db(); cur = db.cursor()
    cur.execute("SELECT DISTINCT region FROM customers ORDER BY region")
    regions = [r["region"] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT category FROM products ORDER BY category")
    categories = [r["category"] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT channel FROM orders ORDER BY channel")
    channels = [r["channel"] for r in cur.fetchall()]
    cur.execute("SELECT MIN(order_date) AS min_d, MAX(order_date) AS max_d FROM orders")
    row = cur.fetchone()
    return jsonify({"regions": regions, "categories": categories, "channels": channels,
                     "min_date": str(row["min_d"]), "max_date": str(row["max_d"])})


@app.route("/api/kpis")
@login_required
def api_kpis():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)

    if category:
        query = f"""SELECT COUNT(DISTINCT o.order_id) AS total_orders,
                COUNT(DISTINCT o.customer_id) AS unique_customers,
                ROUND(SUM(oi.line_total), 2) AS total_revenue,
                ROUND(SUM((oi.unit_price - p.unit_cost) * oi.quantity * (1 - oi.discount_pct)), 2) AS total_profit
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                JOIN order_items oi ON oi.order_id = o.order_id
                JOIN products p ON p.product_id = oi.product_id
                WHERE {where} AND p.category = %s"""
        cur.execute(query, params + [category])
        row = cur.fetchone()
        total_profit = float(row["total_profit"] or 0)
    else:
        query = f"""SELECT COUNT(DISTINCT o.order_id) AS total_orders,
                COUNT(DISTINCT o.customer_id) AS unique_customers,
                ROUND(SUM(o.order_total), 2) AS total_revenue
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id WHERE {where}"""
        cur.execute(query, params)
        row = cur.fetchone()
        pquery = f"""SELECT ROUND(SUM((oi.unit_price - p.unit_cost) * oi.quantity * (1 - oi.discount_pct)), 2) AS profit
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                JOIN order_items oi ON oi.order_id = o.order_id
                JOIN products p ON p.product_id = oi.product_id WHERE {where}"""
        cur.execute(pquery, params)
        total_profit = float(cur.fetchone()["profit"] or 0)

    total_revenue = float(row["total_revenue"] or 0)
    total_orders = row["total_orders"] or 0
    avg_order_value = round(total_revenue / total_orders, 2) if total_orders else 0
    return jsonify({"total_revenue": total_revenue, "total_orders": total_orders,
                     "unique_customers": row["unique_customers"] or 0,
                     "avg_order_value": avg_order_value, "total_profit": total_profit})


@app.route("/api/monthly_trend")
@login_required
def api_monthly_trend():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    if category:
        query = f"""SELECT DATE_FORMAT(o.order_date, '%%Y-%%m') AS month,
                ROUND(SUM(oi.line_total), 2) AS revenue, COUNT(DISTINCT o.order_id) AS orders
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                JOIN order_items oi ON oi.order_id = o.order_id
                JOIN products p ON p.product_id = oi.product_id
                WHERE {where} AND p.category = %s GROUP BY month ORDER BY month"""
        cur.execute(query, params + [category])
    else:
        query = f"""SELECT DATE_FORMAT(o.order_date, '%%Y-%%m') AS month,
                ROUND(SUM(o.order_total), 2) AS revenue, COUNT(*) AS orders
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                WHERE {where} GROUP BY month ORDER BY month"""
        cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0)
    return jsonify(rows)


@app.route("/api/category_breakdown")
@login_required
def api_category_breakdown():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    query = f"""SELECT p.category, ROUND(SUM(oi.line_total), 2) AS revenue,
            ROUND(SUM((oi.unit_price - p.unit_cost) * oi.quantity * (1 - oi.discount_pct)), 2) AS profit
            FROM order_items oi JOIN products p ON p.product_id = oi.product_id
            JOIN orders o ON o.order_id = oi.order_id
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE {where} GROUP BY p.category ORDER BY revenue DESC"""
    cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0); r["profit"] = float(r["profit"] or 0)
    return jsonify(rows)


@app.route("/api/region_breakdown")
@login_required
def api_region_breakdown():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    if category:
        query = f"""SELECT c.region, ROUND(SUM(oi.line_total), 2) AS revenue, COUNT(DISTINCT o.order_id) AS orders
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                JOIN order_items oi ON oi.order_id = o.order_id
                JOIN products p ON p.product_id = oi.product_id
                WHERE {where} AND p.category = %s GROUP BY c.region ORDER BY revenue DESC"""
        cur.execute(query, params + [category])
    else:
        query = f"""SELECT c.region, ROUND(SUM(o.order_total), 2) AS revenue, COUNT(*) AS orders
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                WHERE {where} GROUP BY c.region ORDER BY revenue DESC"""
        cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0)
    return jsonify(rows)


@app.route("/api/channel_breakdown")
@login_required
def api_channel_breakdown():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    if category:
        query = f"""SELECT o.channel, ROUND(SUM(oi.line_total), 2) AS revenue
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                JOIN order_items oi ON oi.order_id = o.order_id
                JOIN products p ON p.product_id = oi.product_id
                WHERE {where} AND p.category = %s GROUP BY o.channel ORDER BY revenue DESC"""
        cur.execute(query, params + [category])
    else:
        query = f"""SELECT o.channel, ROUND(SUM(o.order_total), 2) AS revenue
                FROM orders o JOIN customers c ON c.customer_id = o.customer_id
                WHERE {where} GROUP BY o.channel ORDER BY revenue DESC"""
        cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0)
    return jsonify(rows)


@app.route("/api/top_products")
@login_required
def api_top_products():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    cat_clause = "AND p.category = %s" if category else ""
    query = f"""SELECT p.product_name, p.category, SUM(oi.quantity) AS units_sold,
            ROUND(SUM(oi.line_total), 2) AS revenue
            FROM order_items oi JOIN products p ON p.product_id = oi.product_id
            JOIN orders o ON o.order_id = oi.order_id
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE {where} {cat_clause}
            GROUP BY p.product_id, p.product_name, p.category ORDER BY revenue DESC LIMIT 10"""
    cur.execute(query, params + ([category] if category else []))
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0); r["units_sold"] = int(r["units_sold"] or 0)
    return jsonify(rows)


@app.route("/api/top_customers")
@login_required
def api_top_customers():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    query = f"""SELECT c.customer_name, c.segment, c.region,
            COUNT(DISTINCT o.order_id) AS total_orders, ROUND(SUM(o.order_total), 2) AS lifetime_value
            FROM orders o JOIN customers c ON c.customer_id = o.customer_id
            WHERE {where} GROUP BY c.customer_id, c.customer_name, c.segment, c.region
            ORDER BY lifetime_value DESC LIMIT 10"""
    cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["lifetime_value"] = float(r["lifetime_value"] or 0)
    return jsonify(rows)


@app.route("/api/status_breakdown")
@login_required
def api_status_breakdown():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    clauses = [c for c in clauses if "status" not in c]
    where = " AND ".join(clauses) if clauses else "1=1"
    query = f"""SELECT o.status, COUNT(*) AS orders FROM orders o
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE {where} GROUP BY o.status ORDER BY orders DESC"""
    cur.execute(query, params)
    return jsonify(cur.fetchall())


@app.route("/api/day_of_week")
@login_required
def api_day_of_week():
    db = get_db(); cur = db.cursor()
    clauses, params, category = build_filters()
    where = " AND ".join(clauses)
    query = f"""SELECT DAYNAME(o.order_date) AS day_of_week, DAYOFWEEK(o.order_date) AS dow_num,
            ROUND(SUM(o.order_total), 2) AS revenue
            FROM orders o JOIN customers c ON c.customer_id = o.customer_id
            WHERE {where} GROUP BY day_of_week, dow_num ORDER BY dow_num"""
    cur.execute(query, params)
    rows = cur.fetchall()
    for r in rows:
        r["revenue"] = float(r["revenue"] or 0)
    return jsonify(rows)


# ---------------------------------------------------------------
# 9. START
# ---------------------------------------------------------------
# ---------------------------------------------------------------
# 7b. COLUMN MAPPING — works with ANY sales file: user tells which
#     of THEIR columns means order id, date, price, etc.
# ---------------------------------------------------------------
MAP_FIELDS = [
    ("order_date", "Order date", True),
    ("unit_price", "Unit price (selling price)", True),
    ("order_id", "Order ID / Invoice no.", False),
    ("customer_name", "Customer name", False),
    ("product_name", "Product name", False),
    ("category", "Product category", False),
    ("quantity", "Quantity", False),
    ("line_total", "Sales amount (use if you have no unit price)", False),
    ("region", "Region / State", False),
    ("channel", "Sales channel", False),
    ("status", "Order status", False),
    ("payment_method", "Payment method", False),
    ("unit_cost", "Unit cost (for profit)", False),
    ("discount_pct", "Discount %", False),
]


def guess_column(target, columns):
    """Best guess of which uploaded column matches `target`."""
    for c in columns:
        k = str(c).strip().lower().replace(" ", "_").replace("-", "_")
        if COLUMN_SYNONYMS.get(k, k) == target:
            return c
    return ""


@app.route("/map/<fname>", methods=["GET", "POST"])
@login_required
def map_columns(fname):
    path = os.path.join(UPLOAD_DIR, secure_filename(fname))
    ext = path.rsplit(".", 1)[-1].lower()
    if not os.path.exists(path):
        flash("Uploaded file not found. Please upload again.")
        return redirect(url_for("upload"))
    try:
        raw = read_uploaded_file(path, ext).dropna(how="all")
    except Exception as e:
        flash(f"Could not read file: {e}")
        return redirect(url_for("upload"))
    columns = [str(c) for c in raw.columns]
    raw.columns = columns

    if request.method == "POST":
        data = {}
        for key, label, required in MAP_FIELDS:
            src = request.form.get("map_" + key, "")
            if src in columns:
                data[key] = raw[src]
            elif required and not (key == "unit_price" and request.form.get("map_line_total") in columns):
                flash(f"Please choose a column for: {label}")
                return redirect(url_for("map_columns", fname=fname))
        try:
            df = pd.DataFrame(data)
            if request.form.get("replace") == "yes":
                cur = get_db().cursor()
                for t in ("order_items", "orders", "products", "customers"):
                    cur.execute(f"DELETE FROM {t}")
            counts, report = clean_and_import_sales(df, [])
            session["report"] = report
            session["counts"] = counts
            return redirect(url_for("insights_page"))
        except Exception as e:
            flash(f"Import failed: {e}")
            return redirect(url_for("map_columns", fname=fname))

    fields = [(k, l, r, guess_column(k, columns)) for k, l, r in MAP_FIELDS]
    preview = raw.head(5).fillna("").astype(str).values.tolist()
    return render_template("map.html", fields=fields, columns=columns, preview=preview,
                           fname=fname, total=len(raw), username=current_user.username)


# ---------------------------------------------------------------
# 7c. AUTOMATIC INSIGHTS — reads the cleaned data and writes findings
# ---------------------------------------------------------------
def build_insights():
    cur = get_db().cursor()

    def q(sql, args=()):
        cur.execute(sql, args)
        return cur.fetchall()

    base = ("FROM order_items oi JOIN orders o ON o.order_id=oi.order_id "
            "JOIN products p ON p.product_id=oi.product_id WHERE o.status='Delivered'")
    t = q("SELECT COALESCE(SUM(oi.line_total),0) rev, COUNT(DISTINCT o.order_id) orders, "
          "COALESCE(SUM(oi.line_total - oi.quantity*p.unit_cost),0) profit " + base)[0]
    rev = float(t["rev"])
    if rev <= 0:
        return [dict(kind="warn", title="No sales yet", text="Upload some data to see insights.")]
    out = []
    aov = rev / max(t["orders"], 1)
    margin = float(t["profit"]) / rev * 100
    out.append(dict(kind="info", title="Overall performance",
                    text=f"{t['orders']:,} delivered orders produced {rev:,.0f} in revenue. "
                         f"Average order value is {aov:,.0f} and profit margin is about {margin:.0f}%."))

    cats = q("SELECT p.category c, SUM(oi.line_total) r " + base + " GROUP BY p.category ORDER BY r DESC")
    if len(cats) > 1:
        share = float(cats[0]["r"]) / rev * 100
        kind = "warn" if share > 50 else "good"
        tip = " Too much depends on one category, so consider growing others." if share > 50 else ""
        out.append(dict(kind=kind, title="Top category",
                        text=f"{cats[0]['c']} brings {share:.0f}% of revenue.{tip} "
                             f"The weakest is {cats[-1]['c']} with {float(cats[-1]['r']) / rev * 100:.0f}%."))

    months = q("SELECT DATE_FORMAT(o.order_date,'%%Y-%%m') m, SUM(oi.line_total) r " + base + " GROUP BY m ORDER BY m")
    if len(months) >= 2:
        best = max(months, key=lambda x: x["r"]); worst = min(months, key=lambda x: x["r"])
        out.append(dict(kind="info", title="Best and worst months",
                        text=f"Best month: {best['m']} ({float(best['r']):,.0f}). Weakest month: {worst['m']} ({float(worst['r']):,.0f})."))
        last, prev = float(months[-1]["r"]), float(months[-2]["r"])
        if prev > 0:
            ch = (last - prev) / prev * 100
            out.append(dict(kind="good" if ch >= 0 else "warn", title="Latest month trend",
                            text=f"{months[-1]['m']} revenue is {abs(ch):.0f}% {'higher' if ch >= 0 else 'lower'} "
                                 f"than {months[-2]['m']}."))

    regs = [r for r in q("SELECT c.region g, SUM(oi.line_total) r FROM order_items oi JOIN orders o ON o.order_id=oi.order_id "
                         "JOIN customers c ON c.customer_id=o.customer_id WHERE o.status='Delivered' "
                         "GROUP BY c.region ORDER BY r DESC") if r["g"] != "Unknown"]
    if len(regs) > 1:
        out.append(dict(kind="info", title="Best region",
                        text=f"{regs[0]['g']} leads with {float(regs[0]['r']) / rev * 100:.0f}% of revenue; "
                             f"{regs[-1]['g']} is lowest at {float(regs[-1]['r']) / rev * 100:.0f}%."))

    prods = q("SELECT p.product_name n, SUM(oi.line_total) r " + base + " GROUP BY p.product_id, p.product_name ORDER BY r DESC LIMIT 5")
    if prods:
        top5 = sum(float(x["r"]) for x in prods) / rev * 100
        out.append(dict(kind="info", title="Best-selling products",
                        text=f"'{prods[0]['n']}' is the top product ({float(prods[0]['r']):,.0f}). "
                             f"The top {len(prods)} products make {top5:.0f}% of revenue."))

    cu = q("SELECT c.customer_name n, COUNT(DISTINCT o.order_id) k, SUM(oi.line_total) r FROM order_items oi "
           "JOIN orders o ON o.order_id=oi.order_id JOIN customers c ON c.customer_id=o.customer_id "
           "WHERE o.status='Delivered' GROUP BY c.customer_id, c.customer_name ORDER BY r DESC")
    if len(cu) > 1:
        repeat = sum(1 for x in cu if x["k"] >= 2) / len(cu) * 100
        out.append(dict(kind="good" if repeat >= 30 else "warn", title="Customer loyalty",
                        text=f"{repeat:.0f}% of customers ordered more than once. "
                             f"Top customer '{cu[0]['n']}' spent {float(cu[0]['r']):,.0f}."
                             + ("" if repeat >= 30 else " Offers or loyalty rewards could bring more repeat buyers.")))

    st = q("SELECT status s, COUNT(*) k FROM orders GROUP BY status")
    allo = sum(x["k"] for x in st)
    bad = sum(x["k"] for x in st if x["s"] in ("Cancelled", "Returned"))
    if allo and bad:
        pct = bad / allo * 100
        out.append(dict(kind="warn" if pct > 10 else "good", title="Cancellations and returns",
                        text=f"{pct:.0f}% of all orders were cancelled or returned."
                             + (" This is high; check product quality and delivery." if pct > 10 else " This is healthy.")))

    dow = q("SELECT DAYNAME(o.order_date) d, SUM(oi.line_total) r " + base + " GROUP BY d ORDER BY r DESC")
    if len(dow) > 1:
        out.append(dict(kind="info", title="Best day of the week",
                        text=f"{dow[0]['d']} is the strongest day and {dow[-1]['d']} the weakest."))
    return out


@app.route("/insights")
@login_required
def insights_page():
    return render_template("insights.html", insights=build_insights(), report=session.pop("report", []),
                           counts=session.pop("counts", None), username=current_user.username)


@app.route("/template/sales.xlsx")
@login_required
def sales_template():
    """Downloadable sample Excel in the 'Sales sheet' format."""
    import io
    from flask import send_file
    rows = [
        ["INV1001", "2024-01-15", "Ravi Kumar", "Wireless Mouse", "Electronics", 2, 599, "North", "Website", "Delivered"],
        ["INV1001", "2024-01-15", "Ravi Kumar", "USB Cable", "Electronics", 1, 199, "North", "Website", "Delivered"],
        ["INV1002", "2024-01-16", "Anita Shah", "Yoga Mat", "Sports", 1, 899, "West", "Mobile App", "Delivered"],
    ]
    df = pd.DataFrame(rows, columns=["order_id", "order_date", "customer_name", "product_name", "category",
                                     "quantity", "unit_price", "region", "channel", "status"])
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="sales_template.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")



if __name__ == "__main__":
    init_db_and_load_data()
    app.run(debug=True, port=5000)
