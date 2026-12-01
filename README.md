# E-Commerce Sales Analytics — Final Year Project

A login-protected web dashboard for e-commerce sales analytics, with 3 ways (file, manual entry, SQL file)
to bring in new data, backed by MySQL, plus an optional Power BI connection.

## Folder structure
```
Ecommerce_Sales_Analytics/
├── data/                        sample CSVs + generator script
├── webapp/
│   ├── app.py                   EVERYTHING: Flask routes, MySQL, login, uploads
│   └── templates/
│       ├── login.html
│       ├── index.html           the dashboard
│       └── upload.html          the 4-way data upload page
├── powerbi/
│   ├── export_for_powerbi.py    exports MySQL data as a Power BI star schema
│   └── POWERBI_GUIDE.md         step-by-step Power BI connection guide
└── requirements.txt
```

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start MySQL (HeidiSQL session: user root, password Anamika@123).
#    The database ecommerce_db is created automatically.
#    If your password differs, edit DB_CONFIG in webapp/app.py.

# 3. Run the app (first run auto-creates tables and loads data/*.csv)
cd webapp
python app.py
```

Open **http://127.0.0.1:5000** — default login: `admin` / `admin123`

## Features
- **Interactive dashboard** — click any bar, slice, month or table row to filter the whole dashboard (Power BI style), filter chips, Line/Bar and Bar/Donut switches, % share tooltips, currency selector
- **Smart upload** — many files, a whole folder, and every sheet of each Excel at once; columns are detected automatically, data is cleaned (duplicates, dates, currency symbols, bad rows) and an Insights page explains the results
- **Login system** — Flask-Login, hashed passwords, default admin auto-created
- **Dashboard** — 5 KPI cards + 6 charts (Chart.js), live filters (date/region/category/channel)
- **Upload Data page**, 4 methods:
  1. File upload (CSV / Excel / JSON)
  2. Manual single-record entry (a form)
  3. Run a `.sql` file

- **Power BI** — optional, see `powerbi/POWERBI_GUIDE.md`

## Tech stack
Python (Flask) · MySQL (PyMySQL) · Pandas · HTML/CSS · Chart.js · Flask-Login
