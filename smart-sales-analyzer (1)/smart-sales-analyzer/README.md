# Smart Sales Analyzers

A **100% Python** retail sales data cleaning, interactive filtering, visualization, scenario simulation, natural-language Q&A, and business reporting project (built as a first-year CSE Data Science project — no separate website/frontend required).

## Project Structure

```text
smart-sales-analyzer/
├── data/
│   └── synthetic_retail_sales.csv          # Sample retail sales dataset (5,025 raw rows)
├── outputs/                                # All output screenshots, CSVs & HTML business report
│   ├── 01_terminal_summary_screenshot.png  # Terminal run summary screenshot
│   ├── 02_kpi_dashboard_overview.png       # 2x2 executive dashboard overview screenshot
│   ├── 03_revenue_by_category.png          # Category revenue bar chart
│   ├── 04_revenue_by_region.png            # Regional revenue bar chart
│   ├── 05_top_10_products.png              # Top 10 products by revenue
│   ├── 06_monthly_sales_trend.png          # Monthly sales trend line chart
│   ├── 07_revenue_by_payment_mode.png      # Revenue by payment method
│   ├── 08_scenario_simulation.png          # Actual vs Simulated sales comparison (+15%)
│   ├── 09_qa_chat_examples_screenshot.png  # Natural-language Q&A examples screenshot
│   ├── 10_test_results_screenshot.png      # Automated unittest verification screenshot
│   ├── business_report.html                # Downloadable business report with embedded charts
│   ├── cleaned_sales_data.csv              # Cleaned dataset export
│   └── cleaning_report.csv                 # Data cleaning summary metrics
├── tests/
│   └── test_analyzer.py                    # Edge-case unit test suite
├── smart_sales_analyzer.py                 # Core engine + CLI tool + HTML report generator
├── colab_dashboard.py                      # Interactive ipywidgets dashboard for Colab / Jupyter
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Key Upgrades Implemented

Based on the project concept review, all five core recommendations are built and verified:

1. **Smarter Natural-Language Q&A (`query_sales_data`):** Supports synonyms (`earning`, `income`, `selling`, `aov`, `zone`), specific region/category lookups (e.g., `"sales in South"`, `"Electronics revenue"`), `show data` preview, and clear fallback guidance when a question isn't matched.
2. **Global Filter-Driven KPIs & Charts:** Filter dynamically by `Region`, `Category`, and `Payment_Mode` — every KPI card, table, chart, simulation, and Q&A answer updates automatically (via live multi-select widgets in `colab_dashboard.py` or `--region`, `--category`, `--payment` CLI flags).
3. **Transparent Sales Scenario Simulation:** Clearly displays **Actual sales**, **Simulated sales**, **Absolute difference**, and **Percentage change** in both text and annotated comparison chart.
4. **Automated Edge-Case Testing (`tests/test_analyzer.py`):** Verifies sample CSV cleaning counts, missing-column errors, all-invalid-row handling, empty-filter safety, valid filtering, simulation math, and Q&A fallback behavior.
5. **Downloadable Business Report (`outputs/business_report.html`):** Generates a clean, self-contained HTML report with KPI cards, cleaning stats, category/region/product/payment tables, scenario simulation, and charts.

## Outputs & Screenshots

### 1. Terminal Run Summary
![Terminal Summary Output](outputs/01_terminal_summary_screenshot.png)

### 2. Executive Dashboard Overview (KPIs + 4 Charts)
![Executive Dashboard Overview](outputs/02_kpi_dashboard_overview.png)

### 3. Revenue by Category
![Revenue by Category](outputs/03_revenue_by_category.png)

### 4. Revenue by Region
![Revenue by Region](outputs/04_revenue_by_region.png)

### 5. Top 10 Products by Revenue
![Top 10 Products](outputs/05_top_10_products.png)

### 6. Monthly Sales Trend
![Monthly Sales Trend](outputs/06_monthly_sales_trend.png)

### 7. Revenue by Payment Mode
![Revenue by Payment Mode](outputs/07_revenue_by_payment_mode.png)

### 8. Transparent Sales Scenario Simulation (South Region, +15%)
![Sales Scenario Simulation](outputs/08_scenario_simulation.png)

### 9. Natural-Language Q&A ("Let's Chat") Examples
![Q&A Examples Screenshot](outputs/09_qa_chat_examples_screenshot.png)

### 10. Automated Edge-Case Test Results
![Test Results Screenshot](outputs/10_test_results_screenshot.png)

> A downloadable standalone HTML business report is also generated at [`outputs/business_report.html`](outputs/business_report.html), alongside [`outputs/cleaned_sales_data.csv`](outputs/cleaned_sales_data.csv) and [`outputs/cleaning_report.csv`](outputs/cleaning_report.csv).

## Quick Start (Local Terminal)

```bash
pip install -r requirements.txt

# Interactive CLI menu + report generation
python smart_sales_analyzer.py

# Report-only mode (saves all CSVs, PNG charts, and business_report.html)
python smart_sales_analyzer.py --report-only

# Filter by region/category and simulate a +15% scenario
python smart_sales_analyzer.py --report-only --region South West --category Electronics --simulate-region South --simulate-pct 15

# Run automated tests
python -m unittest discover -s tests -v
```

## Run in Google Colab / Jupyter

Upload the project folder (or clone this repo in Colab) and run:

```python
%run colab_dashboard.py
```

## Required CSV Schema

| Column | Description |
| :--- | :--- |
| `Order_ID` | Unique order identifier |
| `Order_Date` | Date of the order (`YYYY-MM-DD`) |
| `Product` | Product name |
| `Category` | Product category |
| `Region` | Sales region |
| `Quantity` | Positive whole number of units sold |
| `Unit_Price` | Price per single unit |
| `Sales` | Line-item revenue (estimated from `Quantity × Unit_Price` if missing) |
| `Payment_Mode` | Payment method (`Cash`, `UPI`, `Credit Card`, `Debit Card`) |

## Push to GitHub

Inside this folder, run:

```bash
git init
git add .
git commit -m "Smart Sales Analyzers: Python sales analysis with reports, tests & screenshots"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo-name>.git
git push -u origin main
```

## License

MIT License — see [LICENSE](LICENSE).
