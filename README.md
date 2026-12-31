# Smart Sales Analyzers

**Python-powered retail data cleaning, analytics, scenario modeling and business reporting**

[![Python](https://img.shields.io/badge/Language-Python-3776AB?style=for-the-badge&logo=python&logoColor=FFD343)](smart-sales-analyzer%20%281%29/smart-sales-analyzer/smart_sales_analyzer.py) [![pandas](https://img.shields.io/badge/Analysis-pandas-7C3AED?style=for-the-badge&logo=pandas)](smart-sales-analyzer%20%281%29/smart-sales-analyzer) [![Tests](https://img.shields.io/badge/View-Unit%20Tests-16A085?style=for-the-badge)](smart-sales-analyzer%20%281%29/smart-sales-analyzer/tests/test_analyzer.py) [![MIT](https://img.shields.io/badge/License-MIT-1594BD?style=for-the-badge)](LICENSE)

An educational CSE Data Science project converting messy synthetic retail order data into cleaned, filtered KPIs, charts, scenario comparisons, a rule-based natural language Q&A interface and an exportable self-contained HTML business report with embedded PNG charts. No separate web server required.

![Recorded executive dashboard](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/02_kpi_dashboard_overview.png)

## Data quality outcomes

| Recorded report metric | Rows/values |
|---|---:|
| Sample raw rows | 5,025 |
| Duplicate rows removed | 25 |
| Invalid rows removed | 15 |
| Cleaned rows | 4,985 |
| Missing Sales estimated | 10 |
| Missing text values filled | 30 |

These come from the committed sample dataset [cleaning_report.csv](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/cleaning_report.csv), not real customers.

## Reproducible workflow

CSV input → schema validation → deduplication and cleaning → filters → KPIs and visualizations → scenario analysis/Q&A → CSV, PNG and standalone HTML report.

- Dynamic region/category/payment filtering with pandas and NumPy.
- Revenue by product, category, region, payment method, and month.
- Transparent simulated regional sales change; baseline, scenario, difference and percentage.
- Rule-based Q&A over the filtered dataset (not a trained generative model).
- Terminal CLI and optional Colab/Jupyter ipywidgets dashboard.

## Run locally

Python 3.10+, pip, and listed dependencies required.

```bash
git clone https://github.com/akashbasina02-cloud/smart-sales-analyzers-python.git
cd 'smart-sales-analyzers-python/smart-sales-analyzer (1)/smart-sales-analyzer'
python -m pip install -r requirements.txt
python smart_sales_analyzer.py --report-only
python -m unittest discover -s tests -v
```

Example filtered run:

```bash
python smart_sales_analyzer.py --report-only --region South West --category Electronics --simulate-region South --simulate-pct 15
```

Run `python smart_sales_analyzer.py` without flags for interactive CLI. Use `%run colab_dashboard.py` inside a notebook after changing into the application directory. Eight unit tests passed locally on 1 January 2027, covering cleaning counts, missing columns, invalid rows, empty filters, valid filtering, scenario math, Q&A fallback and embedded charts in the portable HTML report. The report-only CLI also completed end-to-end, generating 10 output files. The checked-in report contains seven inline PNG charts and can be downloaded and opened without separate image files.

[Source and full setup](smart-sales-analyzer%20%281%29/smart-sales-analyzer/README.md) • [Test suite](smart-sales-analyzer%20%281%29/smart-sales-analyzer/tests) • [Sample data](smart-sales-analyzer%20%281%29/smart-sales-analyzer/data/synthetic_retail_sales.csv) • [All recorded outputs](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs) • [Business report HTML](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/business_report.html) (download/open locally)

| Scenario simulation | Regional sales |
|---|---|
| ![Scenario](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/08_scenario_simulation.png) | ![Region](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/04_revenue_by_region.png) |

License: [MIT](LICENSE). **Portfolio:** [Basina Akash](https://github.com/akashbasina02-cloud).
