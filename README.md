# Smart Sales Analyzers

<p align="center"><a href="#run-locally"><img src="readme-overview.svg" width="100%" alt="SMART SALES ANALYZERS: 5,025 Raw records; 4,985 Cleaned rows; 18 Tests passed"/></a></p>

[![Try: Quick start](https://img.shields.io/badge/Try-Quick%20start-16A085?style=for-the-badge)](#run-locally) [![Inspect: Open application](https://img.shields.io/badge/Inspect-Open%20application-7C3AED?style=for-the-badge)](smart-sales-analyzer%20%281%29/smart-sales-analyzer/README.md) [![CI: Verified run](https://img.shields.io/badge/CI-Verified%20run-DB2777?style=for-the-badge)](https://github.com/akashbasina02-cloud/smart-sales-analyzers-python/actions/runs/53114831374)


**Python-powered retail data cleaning, analytics, scenario modeling and business reporting**

[![Python](https://img.shields.io/badge/Language-Python-3776AB?style=for-the-badge&logo=python&logoColor=FFD343)](smart-sales-analyzer%20%281%29/smart-sales-analyzer/smart_sales_analyzer.py) [![pandas](https://img.shields.io/badge/Analysis-pandas-7C3AED?style=for-the-badge&logo=pandas)](smart-sales-analyzer%20%281%29/smart-sales-analyzer) [![Tests](https://img.shields.io/badge/View-Unit%20Tests-16A085?style=for-the-badge)](smart-sales-analyzer%20%281%29/smart-sales-analyzer/tests/test_analyzer.py) [![MIT](https://img.shields.io/badge/License-MIT-1594BD?style=for-the-badge)](LICENSE)

An educational CSE Data Science project converting messy synthetic retail order data into cleaned, filtered KPIs, charts, scenario comparisons, a rule-based natural language Q&A interface and an exportable self-contained HTML business report with embedded PNG charts. No separate web server required.

![Recorded executive dashboard](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/02_kpi_dashboard_overview.png)

> **Application folder:** [Open the full technical README](smart-sales-analyzer%20%281%29/smart-sales-analyzer/README.md) for complete setup, source map, report gallery and data-quality verification.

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

CSV input → strict schema and record-shape checks → exact duplicate detection and row validation → quality audit → filtering and analytics → CSV, PNG, standalone HTML and a run manifest.

### Reproducible data-quality audit

The terminal pipeline now writes one audit record per source data record, including accepted, duplicate and rejected dispositions; multiple rejection reason codes; and explicit blank-value repair flags. The output manifest records a SHA-256 checksum of the source, filter/scenario settings, pre-filter quality totals, exported row count, and checksums for all generated output files other than the manifest itself. This separates ingestion quality from business filtering and makes a run traceable without publishing personal data.

The included synthetic data still reconciles exactly: **5,025 = 4,985 accepted + 25 duplicate + 15 rejected**. Only blank Sales values are estimated (10 sample rows); malformed supplied values are rejected. Leading zeros and literal identifiers such as `NA` remain intact.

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
python smart_sales_analyzer.py --report-only --output-dir run-output
python -m unittest discover -s tests -v
```

Example filtered run:

```bash
python smart_sales_analyzer.py --report-only --region South West --category Electronics --simulate-region South --simulate-pct 15 --output-dir filtered-output
```

Run `python smart_sales_analyzer.py` without flags for interactive CLI. Use `%run colab_dashboard.py` inside a notebook after changing into the application directory. **18 automated tests passed locally on 1 January 2027; [GitHub Actions passed](https://github.com/akashbasina02-cloud/smart-sales-analyzers-python/actions/runs/53114831374)**, including a subprocess CLI test that reconciles the audit and verifies all generated output checksums. Full and filtered runs exported 4,985 and 640 cleaned rows respectively, with 12 output files each, including `quality_audit.csv` and `run_manifest.json`. See the application README for the audit schema, validation policy and limitations. The checked-in business report and screenshots are prior sample outputs; regenerate reports in a separate directory for current audit evidence.

[Source and full setup](smart-sales-analyzer%20%281%29/smart-sales-analyzer/README.md) • [Test suite](smart-sales-analyzer%20%281%29/smart-sales-analyzer/tests) • [Sample data](smart-sales-analyzer%20%281%29/smart-sales-analyzer/data/synthetic_retail_sales.csv) • [All recorded outputs](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs) • [Business report HTML](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/business_report.html) (download/open locally)

| Scenario simulation | Regional sales |
|---|---|
| ![Scenario](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/08_scenario_simulation.png) | ![Region](smart-sales-analyzer%20%281%29/smart-sales-analyzer/outputs/04_revenue_by_region.png) |

License: [MIT](LICENSE). **Portfolio:** [Basina Akash](https://github.com/akashbasina02-cloud).
