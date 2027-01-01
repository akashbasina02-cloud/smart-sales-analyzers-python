# Smart Sales Analyzers

<p align="center"><a href="#quick-start-local-terminal-python-310"><img src="../../readme-overview.svg" width="100%" alt="SMART SALES ANALYZERS: 5,025 Raw records; 4,985 Cleaned rows; 18 Tests passed"/></a></p>

[![Run: Python CLI](https://img.shields.io/badge/Run-Python%20CLI-16A085?style=for-the-badge)](#quick-start-local-terminal-python-310) [![Inspect: Core engine](https://img.shields.io/badge/Inspect-Core%20engine-7C3AED?style=for-the-badge)](smart_sales_analyzer.py) [![CI: 18 tests](https://img.shields.io/badge/CI-18%20tests-DB2777?style=for-the-badge)](https://github.com/akashbasina02-cloud/smart-sales-analyzers-python/actions/runs/53114831374) [![Report: HTML download](https://img.shields.io/badge/Report-HTML%20download-1594BD?style=for-the-badge)](outputs/business_report.html)

[Quick start](#quick-start-local-terminal-python-310) · [Data quality](#data-ingestion-and-quality-audit) · [Report gallery](#outputs--screenshots) · [Verification](#verification) · [CSV schema](#required-csv-schema)


A **100% Python** retail sales data cleaning, interactive filtering, visualization, scenario simulation, natural-language Q&A, and business reporting project (built as a first-year CSE Data Science project — no separate website/frontend required).

## Project at a glance

| Raw input | Cleaned rows | Duplicate | Rejected | Automated tests |
|:---:|:---:|:---:|:---:|:---:|
| 5,025 | 4,985 | 25 | 15 | 18 |

![Recorded dashboard](outputs/02_kpi_dashboard_overview.png)

```mermaid
flowchart LR
 A[Raw CSV] --> B[Schema validation]
 B --> C[Exact duplicate detection]
 C --> D[Row validation and audit]
 D --> E[Filter and KPI engine]
 E --> F[Charts and HTML report]
 D --> G[Quality CSV]
 F --> H[SHA-256 manifest]
 G --> H
```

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
│   ├── cleaning_report.csv                 # Data cleaning summary metrics
│   ├── quality_audit.csv                   # Generated: one disposition per data record
│   └── run_manifest.json                   # Generated: input/output SHA-256 + configuration
├── tests/
│   └── test_analyzer.py                    # Edge-case unit test suite
├── smart_sales_analyzer.py                 # Core engine + CLI tool + HTML report generator
├── colab_dashboard.py                      # Interactive ipywidgets dashboard for Colab / Jupyter
├── requirements.txt
├── LICENSE
└── README.md
```

## Data ingestion and quality audit

This Python pipeline validates the shape of a UTF-8 CSV before processing. Duplicate or blank header names and records with extra or missing fields fail the batch; a completely empty CSV record is ignored. Each parsed data record (1-based, excluding header and empty records; not a physical line number) receives one disposition:

| Disposition | Rule |
|---|---|
| Accepted | Passes required ID, date, product and finite numeric checks |
| Duplicate | Repeats a prior exact parsed record across all columns; first copy retained |
| Rejected | One or more invalid fields; reason codes retained in the audit |

Dates must use ISO `YYYY-MM-DD`. Quantity must be a positive whole number within the exactly representable integer range up to 2^53−1; Unit_Price and Sales must be finite and nonnegative. Only **blank** Sales are estimated from Quantity × Unit_Price; malformed or infinite supplied amounts are rejected. Optional blank category, region and payment mode are filled with `Unknown`, while identifiers remain text (including leading zeros and the literal value `NA`). Multiple different line items in the same order remain valid.

**Actual sample reconciliation:** 5,025 raw records = 4,985 accepted + 25 exact duplicates + 15 rejected. Accepted rows include 10 blank Sales estimates and 30 optional-text fills. The audit records dispositions and repairs without duplicating the source row contents.

CLI-generated artifacts include:

- `quality_audit.csv`: `source_record`, `disposition`, `reason`, `sales_estimated`, `optional_text_fills` for all records, before filtering.
- `run_manifest.json`: source basename and SHA-256, input quality totals, chosen filters and scenario, number of exported rows, output names and SHA-256 for all 11 output files other than the manifest itself.
- `cleaned_sales_data.csv` and dashboard/report outputs are scoped to the active filter, while cleaning totals and audit cover the whole source.

Use a separate `--output-dir` for each run to keep historic reports from being overwritten. This is a local, in-memory batch pipeline, not a distributed or streaming platform. Exact row equality is not business-key deduplication (line items may share an order ID), and checksums demonstrate file identity, not data truth or authorship. The sample is synthetic; no real operational validation is claimed.

## Key Upgrades Implemented

These core capabilities are implemented:

1. **Smarter Natural-Language Q&A (`query_sales_data`):** Supports synonyms (`earning`, `income`, `selling`, `aov`, `zone`), specific region/category lookups (e.g., `"sales in South"`, `"Electronics revenue"`), `show data` preview, and clear fallback guidance when a question isn't matched.
2. **Global Filter-Driven KPIs & Charts:** Filter dynamically by `Region`, `Category`, and `Payment_Mode` — every KPI card, table, chart, simulation, and Q&A answer updates automatically (via live multi-select widgets in `colab_dashboard.py` or `--region`, `--category`, `--payment` CLI flags).
3. **Transparent Sales Scenario Simulation:** Clearly displays **Actual sales**, **Simulated sales**, **Absolute difference**, and **Percentage change** in both text and annotated comparison chart.
4. **Automated Edge-Case Testing (`tests/test_analyzer.py`):** Verifies sample CSV cleaning counts, missing-column errors, all-invalid-row handling, empty-filter safety, valid filtering, simulation math, and Q&A fallback behavior.
5. **Downloadable Business Report (`outputs/business_report.html`):** Generates a clean, self-contained HTML report with inline chart PNGs, KPI cards, cleaning stats, category/region/product/payment tables, scenario simulation, and charts.

6. **Auditable ingestion:** strict schema and record validation, row dispositions, repair flags, isolated output folders and checksum manifests.

## Outputs & Screenshots

These screenshots are authentic recorded sample outputs, not fresh runs. Open a group below to explore the report.

<details>
<summary><b>Executive dashboard and terminal output</b></summary>

### 1. Terminal Run Summary
![Terminal Summary Output](outputs/01_terminal_summary_screenshot.png)

### 2. Executive Dashboard Overview (KPIs + 4 Charts)
![Executive Dashboard Overview](outputs/02_kpi_dashboard_overview.png)

</details>

<details>
<summary><b>Revenue analytics and scenario simulation</b></summary>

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

</details>

<details>
<summary><b>Assistant and historical test screenshots</b></summary>

### 9. Natural-Language Q&A ("Let's Chat") Examples
![Q&A Examples Screenshot](outputs/09_qa_chat_examples_screenshot.png)

### 10. Historical automated test screenshot
![Test Results Screenshot](outputs/10_test_results_screenshot.png)

</details>

> A downloadable standalone HTML business report with embedded chart PNGs is also generated at [`outputs/business_report.html`](outputs/business_report.html), alongside [`outputs/cleaned_sales_data.csv`](outputs/cleaned_sales_data.csv) and [`outputs/cleaning_report.csv`](outputs/cleaning_report.csv).

## Quick Start (Local Terminal; Python 3.10+)

```bash
pip install -r requirements.txt

# Interactive CLI menu + report generation
python smart_sales_analyzer.py

# Report-only mode (saves all CSVs, PNG charts, business_report.html, audit and manifest)
python smart_sales_analyzer.py --report-only --output-dir run-output

# Filter by region/category and simulate a +15% scenario
python smart_sales_analyzer.py --report-only --region South West --category Electronics --simulate-region South --simulate-pct 15 --output-dir filtered-output

# Run automated tests
python -m unittest discover -s tests -v
```

### Verification

On 1 January 2027, 18 automated tests passed locally and [GitHub Actions passed](https://github.com/akashbasina02-cloud/smart-sales-analyzers-python/actions/runs/53114831374), including malformed CSV structure, duplicate headers, preserved IDs, invalid Sales, multi-reason rejection, same-order line items, numeric overflow, scenario validation, checksum reconciliation, and an actual filtered report-only subprocess. Full and filtered synthetic sample CLI runs produced 12 files each, exported 4,985 and 640 rows respectively, and all 11 recorded output checksums were verified in both runs. The project uses floating-point analytics, not accounting-grade decimal arithmetic; it has not been tested at production scale. The notebook retains its existing dashboard and cleaning interface; the manifest and audit exports described above are available through the CLI.

## Run in Google Colab / Jupyter

Upload the project folder (or clone this repo in Colab) and run:

```python
%run colab_dashboard.py
```

## Required CSV Schema

| Column | Description |
| :--- | :--- |
| `Order_ID` | Order identifier; may repeat across distinct line items |
| `Order_Date` | Date of the order (`YYYY-MM-DD`) |
| `Product` | Product name |
| `Category` | Product category |
| `Region` | Sales region |
| `Quantity` | Positive whole number of units sold |
| `Unit_Price` | Price per single unit |
| `Sales` | Finite nonnegative line-item revenue (estimated from `Quantity × Unit_Price` only if blank) |
| `Payment_Mode` | Payment method (`Cash`, `UPI`, `Credit Card`, `Debit Card`) |

## Repository layout

The repository root README provides a concise portfolio overview. Keep developing and running this project from its nested application directory.

## License

MIT License — see [LICENSE](LICENSE).
