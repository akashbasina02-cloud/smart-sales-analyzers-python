"""SMART SALES ANALYZERS
Python-only retail sales data cleaning, filtering, analysis, visualization,
scenario simulation, natural-language Q&A, and business report generator.

Run locally from terminal (saves outputs & opens interactive menu):
    python smart_sales_analyzer.py

Run non-interactively to generate all CSVs, charts, and HTML business report:
    python smart_sales_analyzer.py --report-only

Filter by region, category, or payment method:
    python smart_sales_analyzer.py --report-only --region South West --category Electronics

Run a transparent what-if sales simulation:
    python smart_sales_analyzer.py --report-only --simulate-region South --simulate-pct 15

For Google Colab / Jupyter interactive ipywidgets dashboard, run:
    %run colab_dashboard.py
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path
import sys
import html

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

TITLE = "SMART SALES ANALYZERS"
REQUIRED_COLUMNS = [
    "Order_ID",
    "Order_Date",
    "Product",
    "Category",
    "Region",
    "Quantity",
    "Unit_Price",
    "Sales",
    "Payment_Mode",
]


def get_base_dir() -> Path:
  """Return the project root directory safely in scripts and notebooks."""
  if "__file__" in globals():
    return Path(__file__).resolve().parent
  return Path.cwd()


def get_output_dir() -> Path:
  """Return the outputs directory, preferring /content/outputs in Google Colab."""
  base_dir = get_base_dir()
  if "google.colab" in sys.modules and Path("/content").exists():
    output_dir = Path("/content/outputs")
  else:
    output_dir = base_dir / "outputs"
  output_dir.mkdir(parents=True, exist_ok=True)
  return output_dir


def find_csv_path(explicit_path: str | None = None) -> Path:
  """Locate the sales CSV file from an explicit path, common folders, or Colab upload."""
  if explicit_path:
    path = Path(explicit_path).expanduser().resolve()
    if not path.is_file():
      raise FileNotFoundError(f"CSV file not found: {path}")
    return path

  base_dir = get_base_dir()
  candidates = [
      base_dir / "data" / "synthetic_retail_sales.csv",
      base_dir / "synthetic_retail_sales.csv",
      Path.cwd() / "data" / "synthetic_retail_sales.csv",
      Path.cwd() / "synthetic_retail_sales.csv",
      Path("/content/data/synthetic_retail_sales.csv"),
      Path("/content/synthetic_retail_sales.csv"),
      Path("/content/synthetic_retail_sales (1).csv"),
      Path.cwd() / "synthetic_retail_sales (1).csv",
  ]
  for path in candidates:
    if path.is_file():
      return path

  for search_dir in (base_dir / "data", Path.cwd()):
    if search_dir.is_dir():
      csvs = sorted(search_dir.glob("*.csv"))
      if len(csvs) == 1:
        return csvs[0]

  try:
    from google.colab import files  # type: ignore

    print("Upload your sales CSV file to begin.")
    uploaded = files.upload()
    if not uploaded:
      raise RuntimeError(
          "No file was uploaded. Run again and upload a CSV file."
      )
    return Path("/content") / next(iter(uploaded.keys()))
  except ImportError as exc:
    raise FileNotFoundError(
        "Sales CSV not found. Place 'synthetic_retail_sales.csv' in the"
        " 'data/' folder or pass --csv path/to/file.csv."
    ) from exc


def load_and_clean_with_audit(
    path: Path | str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int], pd.DataFrame]:
  """Read a UTF-8 CSV and produce cleaned data plus one disposition per input record.

  A malformed CSV shape or ambiguous header fails the entire batch. Row-level
  business errors are rejected, not silently repaired, except documented blank
  Sales estimates and optional text fills. Record numbers are 1-based data
  records (excluding the header and completely empty records), not line numbers.
  """
  source = Path(path).read_bytes()
  reader = csv.reader(io.StringIO(source.decode("utf-8-sig"), newline=""), strict=True)
  try:
    header = next(reader)
  except StopIteration as exc:
    raise ValueError("The CSV is empty.") from exc
  columns = [name.strip() for name in header]
  if not columns or "" in columns or len(set(columns)) != len(columns):
    raise ValueError("The CSV has a blank or duplicate column name.")
  missing = [col for col in REQUIRED_COLUMNS if col not in columns]
  if missing:
    raise ValueError("The CSV is missing required columns: " + ", ".join(missing))

  records = []
  for row in reader:
    if not row:
      continue
    if len(row) != len(columns):
      raise ValueError(f"CSV record {len(records) + 1} has {len(row)} fields; expected {len(columns)}.")
    records.append(row)
  raw = pd.DataFrame(records, columns=columns, dtype="string")
  raw.attrs["source_sha256"] = hashlib.sha256(source).hexdigest()
  original_rows = len(raw)
  duplicates = raw.duplicated()
  df = raw.loc[~duplicates].copy()

  df["Order_Date"] = pd.to_datetime(
      df["Order_Date"].str.strip().where(df["Order_Date"].str.strip().str.fullmatch(r"\d{4}-\d{2}-\d{2}")),
      format="%Y-%m-%d", errors="coerce",
  )
  sales_was_missing = df["Sales"].str.strip().eq("")
  for col in ("Quantity", "Unit_Price", "Sales"):
    # Convert explicitly to float for a stable numeric dtype and finite checks.
    df[col] = pd.to_numeric(df[col].str.strip(), errors="coerce").astype("float64")
    df[col] = df[col].replace([np.inf, -np.inf], np.nan)

  for col in ("Order_ID", "Product", "Category", "Region", "Payment_Mode"):
    df[col] = df[col].str.strip().replace("", pd.NA)

  # Estimate only genuinely blank values; malformed, negative or infinite
  # supplied Sales are errors, not blanks. Guard multiplication overflow.
  df.loc[sales_was_missing, "Sales"] = (
      df.loc[sales_was_missing, "Quantity"] * df.loc[sales_was_missing, "Unit_Price"]
  )
  df["Sales"] = df["Sales"].replace([np.inf, -np.inf], np.nan)
  checks = {
      "invalid_order_date": df["Order_Date"].isna(),
      "missing_order_id": df["Order_ID"].isna(),
      "missing_product": df["Product"].isna(),
      "invalid_quantity": (
          df["Quantity"].isna() | (df["Quantity"] <= 0)
          | (df["Quantity"] % 1 != 0) | (df["Quantity"] > 2**53 - 1)
      ),
      "invalid_unit_price": df["Unit_Price"].isna() | (df["Unit_Price"] < 0),
      "invalid_sales": df["Sales"].isna() | (df["Sales"] < 0),
  }
  errors = pd.DataFrame(checks, index=df.index)
  valid = ~errors.any(axis=1)
  invalid_rows = int((~valid).sum())

  audit = pd.DataFrame({
      "source_record": np.arange(1, original_rows + 1),
      "disposition": "accepted",
      "reason": "",
      "sales_estimated": False,
      "optional_text_fills": 0,
  }, index=raw.index)
  audit.loc[duplicates, ["disposition", "reason"]] = ["duplicate", "exact_duplicate"]
  invalid_index = df.index[~valid]
  audit.loc[invalid_index, "disposition"] = "rejected"
  audit.loc[invalid_index, "reason"] = errors.loc[invalid_index].apply(
      lambda row: ";".join(name for name, failed in row.items() if failed), axis=1
  ) if len(invalid_index) else ""
  df = df.loc[valid].copy()
  if df.empty:
    raise ValueError("No valid records remain after cleaning. Please check your CSV.")

  text_cols = ["Category", "Region", "Payment_Mode"]
  text_counts = df[text_cols].isna().sum(axis=1)
  audit.loc[df.index, "sales_estimated"] = sales_was_missing.loc[df.index]
  audit.loc[df.index, "optional_text_fills"] = text_counts
  df["Quantity"] = df["Quantity"].astype("int64")
  df[text_cols] = df[text_cols].fillna("Unknown")
  df["Month"] = df["Order_Date"].dt.to_period("M").astype(str)
  df["Year"] = df["Order_Date"].dt.year

  if not np.isfinite(df["Sales"].sum()):
    raise ValueError("Total Sales exceeds the supported finite numeric range.")
  report = {
      "Original rows": original_rows,
      "Duplicate rows removed": int(duplicates.sum()),
      "Invalid rows removed": invalid_rows,
      "Cleaned rows": len(df),
      "Missing Sales estimated": int(audit["sales_estimated"].sum()),
      "Missing text values filled": int(audit["optional_text_fills"].sum()),
  }
  if original_rows != report["Duplicate rows removed"] + invalid_rows + len(df):
    raise RuntimeError("Input row reconciliation failed.")
  return raw, df, report, audit


def load_and_clean(
    path: Path | str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
  """Backward-compatible cleaning entry point used by the notebook."""
  raw, cleaned, report, _ = load_and_clean_with_audit(path)
  return raw, cleaned, report


def filter_dataframe(
    df: pd.DataFrame,
    regions: list[str] | tuple[str, ...] | None = None,
    categories: list[str] | tuple[str, ...] | None = None,
    payments: list[str] | tuple[str, ...] | None = None,
) -> pd.DataFrame:
  """Filter the sales DataFrame by optional region, category, and payment selections."""
  filtered = df.copy()
  if regions:
    reg_set = {r.strip().lower() for r in regions if r and r.strip()}
    if reg_set:
      filtered = filtered[
          filtered["Region"].astype(str).str.lower().isin(reg_set)
      ]
  if categories:
    cat_set = {c.strip().lower() for c in categories if c and c.strip()}
    if cat_set:
      filtered = filtered[
          filtered["Category"].astype(str).str.lower().isin(cat_set)
      ]
  if payments:
    pay_set = {p.strip().lower() for p in payments if p and p.strip()}
    if pay_set:
      filtered = filtered[
          filtered["Payment_Mode"].astype(str).str.lower().isin(pay_set)
      ]
  return filtered.copy()


def money(value: float) -> str:
  """Format a numeric value with commas and 2 decimal places."""
  return f"{float(value):,.2f}"


def compute_kpis(df: pd.DataFrame) -> dict[str, float | int]:
  """Compute headline retail sales KPIs safely (handles empty DataFrames)."""
  if df.empty:
    return {
        "Total Revenue": 0.0,
        "Units Sold": 0,
        "Unique Orders": 0,
        "Average Order Value": 0.0,
        "Largest Order Value": 0.0,
    }
  order_totals = df.groupby("Order_ID")["Sales"].sum()
  return {
      "Total Revenue": float(df["Sales"].sum()),
      "Units Sold": sum(map(int, df["Quantity"])),
      "Unique Orders": int(df["Order_ID"].nunique()),
      "Average Order Value": float(order_totals.mean()),
      "Largest Order Value": float(order_totals.max()),
  }


def grouped_sales(df: pd.DataFrame, column: str) -> pd.Series:
  """Sum sales grouped by a categorical column, descending."""
  if df.empty:
    return pd.Series(dtype=float, name="Sales")
  return (
      df.groupby(column, dropna=False)["Sales"]
      .sum()
      .sort_values(ascending=False)
  )


def _format_axis_numbers(axis) -> None:
  """Format large tick values with commas instead of scientific notation."""
  axis.set_major_formatter(FuncFormatter(lambda x, _pos: f"{x:,.0f}"))


def make_bar(
    series: pd.Series,
    title: str,
    xlabel: str,
    ylabel: str = "Revenue",
    horizontal: bool = False,
    color: str = "#0284c7",
    save_path: Path | None = None,
    show: bool = True,
) -> plt.Figure | None:
  """Create a clean bar chart, optionally saving to disk and/or displaying."""
  if series.empty:
    print(f"No data available for chart: {title}")
    return None

  fig, ax = plt.subplots(figsize=(9, 4.5))
  if horizontal:
    ordered = series.sort_values()
    ordered.plot(kind="barh", ax=ax, color=color, edgecolor="none")
    ax.set_xlabel(ylabel)
    ax.set_ylabel(xlabel)
    ax.grid(axis="x", linestyle="--", alpha=0.3)
    _format_axis_numbers(ax.xaxis)
  else:
    series.plot(kind="bar", ax=ax, color=color, edgecolor="none")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", labelrotation=25)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    _format_axis_numbers(ax.yaxis)

  ax.set_title(title, fontweight="bold", pad=12, color="#0f172a")
  ax.spines["top"].set_visible(False)
  ax.spines["right"].set_visible(False)
  fig.tight_layout()

  if save_path is not None:
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")

  if show:
    plt.show()
  else:
    plt.close(fig)
  return fig


def make_line(
    series: pd.Series,
    title: str,
    xlabel: str = "Month",
    ylabel: str = "Revenue",
    save_path: Path | None = None,
    show: bool = True,
) -> plt.Figure | None:
  """Create a clean line chart for monthly sales trends."""
  if series.empty:
    print(f"No data available for chart: {title}")
    return None

  fig, ax = plt.subplots(figsize=(10, 4.3))
  series.plot(marker="o", linewidth=2.3, ax=ax, color="#0369a1")
  ax.fill_between(range(len(series)), series.values, alpha=0.1, color="#0284c7")
  ax.set_title(title, fontweight="bold", pad=12, color="#0f172a")
  ax.set_xlabel(xlabel)
  ax.set_ylabel(ylabel)
  ax.set_xticks(range(len(series)))
  ax.set_xticklabels(series.index, rotation=40, ha="right")
  ax.grid(True, linestyle="--", alpha=0.3)
  ax.spines["top"].set_visible(False)
  ax.spines["right"].set_visible(False)
  _format_axis_numbers(ax.yaxis)
  fig.tight_layout()

  if save_path is not None:
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")

  if show:
    plt.show()
  else:
    plt.close(fig)
  return fig


def make_dashboard_overview(
    df: pd.DataFrame, save_path: Path, show: bool = False
) -> plt.Figure | None:
  """Create a 2x2 executive dashboard overview PNG with KPI header cards."""
  if df.empty:
    return None

  kpis = compute_kpis(df)
  category = grouped_sales(df, "Category")
  region = grouped_sales(df, "Region")
  products = grouped_sales(df, "Product").head(8).sort_values()
  monthly = df.groupby("Month")["Sales"].sum().sort_index()

  fig = plt.figure(figsize=(14, 9), facecolor="#f8fafc")
  fig.suptitle(
      "SMART SALES ANALYZERS — Executive Dashboard Overview",
      fontsize=18,
      fontweight="bold",
      color="#0f172a",
      y=0.97,
  )

  # KPI row
  kpi_items = [
      ("TOTAL REVENUE", money(kpis["Total Revenue"]), "#0369a1"),
      ("UNITS SOLD", f"{kpis['Units Sold']:,}", "#0f766e"),
      ("UNIQUE ORDERS", f"{kpis['Unique Orders']:,}", "#4338ca"),
      ("AVG ORDER VALUE", money(kpis["Average Order Value"]), "#b45309"),
  ]
  for i, (label, value, accent) in enumerate(kpi_items):
    ax_k = fig.add_axes([0.05 + i * 0.23, 0.80, 0.21, 0.11])
    ax_k.set_facecolor("white")
    ax_k.set_xticks([])
    ax_k.set_yticks([])
    for spine in ax_k.spines.values():
      spine.set_edgecolor("#cbd5e1")
      spine.set_linewidth(1.2)
    ax_k.barh([0.5], [1.0], height=1.0, color="white")
    ax_k.text(
        0.08, 0.70, label, fontsize=9, fontweight="bold", color="#64748b",
        transform=ax_k.transAxes,
    )
    ax_k.text(
        0.08, 0.28, value, fontsize=15, fontweight="bold", color=accent,
        transform=ax_k.transAxes,
    )
    ax_k.axhline(0.98, color=accent, linewidth=4)

  # 4 subplot panels
  gs = fig.add_gridspec(2, 2, left=0.07, right=0.96, top=0.74, bottom=0.08, wspace=0.28, hspace=0.40)

  ax1 = fig.add_subplot(gs[0, 0])
  category.sort_values().plot(kind="barh", ax=ax1, color="#0284c7")
  ax1.set_title("Revenue by Category", fontweight="bold", color="#0f172a")
  ax1.set_xlabel("Revenue")
  ax1.set_ylabel("")
  ax1.grid(axis="x", linestyle="--", alpha=0.3)
  _format_axis_numbers(ax1.xaxis)
  ax1.spines["top"].set_visible(False)
  ax1.spines["right"].set_visible(False)

  ax2 = fig.add_subplot(gs[0, 1])
  region.plot(kind="bar", ax=ax2, color="#0f766e")
  ax2.set_title("Revenue by Region", fontweight="bold", color="#0f172a")
  ax2.set_xlabel("")
  ax2.set_ylabel("Revenue")
  ax2.tick_params(axis="x", labelrotation=20)
  ax2.grid(axis="y", linestyle="--", alpha=0.3)
  _format_axis_numbers(ax2.yaxis)
  ax2.spines["top"].set_visible(False)
  ax2.spines["right"].set_visible(False)

  ax3 = fig.add_subplot(gs[1, 0])
  products.plot(kind="barh", ax=ax3, color="#4338ca")
  ax3.set_title("Top 8 Products by Revenue", fontweight="bold", color="#0f172a")
  ax3.set_xlabel("Revenue")
  ax3.set_ylabel("")
  ax3.grid(axis="x", linestyle="--", alpha=0.3)
  from matplotlib.ticker import MaxNLocator
  ax3.xaxis.set_major_locator(MaxNLocator(nbins=5))
  ax3.xaxis.set_major_formatter(FuncFormatter(lambda x, _pos: f"{x/1e6:.0f}M" if x >= 1e6 else f"{x:,.0f}"))
  ax1.xaxis.set_major_locator(MaxNLocator(nbins=5))
  ax1.xaxis.set_major_formatter(FuncFormatter(lambda x, _pos: f"{x/1e6:.0f}M" if x >= 1e6 else f"{x:,.0f}"))
  ax3.spines["top"].set_visible(False)
  ax3.spines["right"].set_visible(False)

  ax4 = fig.add_subplot(gs[1, 1])
  monthly.plot(marker="o", linewidth=2, ax=ax4, color="#b45309")
  ax4.set_title("Monthly Sales Trend", fontweight="bold", color="#0f172a")
  ax4.set_xlabel("")
  ax4.set_ylabel("Revenue")
  ax4.set_xticks(range(len(monthly)))
  ax4.set_xticklabels(monthly.index, rotation=35, ha="right", fontsize=8)
  ax4.grid(True, linestyle="--", alpha=0.3)
  _format_axis_numbers(ax4.yaxis)
  ax4.spines["top"].set_visible(False)
  ax4.spines["right"].set_visible(False)

  save_path.parent.mkdir(parents=True, exist_ok=True)
  fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="#f8fafc")
  if show:
    plt.show()
  else:
    plt.close(fig)
  return fig


def simulate_region_sales(
    df: pd.DataFrame, region: str, pct_change: float
) -> dict[str, float | str]:
  """Calculate actual vs simulated revenue transparently for a region."""
  if not np.isfinite(pct_change) or pct_change < -100:
    raise ValueError("Percentage change must be finite and at least -100%.")
  actual = float(df.loc[df["Region"].astype(str) == region, "Sales"].sum())
  simulated = actual * (1.0 + pct_change / 100.0)
  if not np.isfinite(simulated):
    raise ValueError("Simulated revenue exceeds the supported finite range.")
  return {
      "region": region,
      "pct_change": float(pct_change),
      "actual": actual,
      "simulated": simulated,
      "difference": simulated - actual,
  }


def make_simulation_chart(
    sim: dict[str, float | str], save_path: Path | None = None, show: bool = False
) -> plt.Figure:
  """Create a transparent Actual vs Simulated comparison chart with annotations."""
  actual = float(sim["actual"])
  simulated = float(sim["simulated"])
  diff = float(sim["difference"])
  pct = float(sim["pct_change"])
  region = str(sim["region"])

  fig, ax = plt.subplots(figsize=(8.2, 4.6))
  labels = ["Actual Sales", f"Simulated ({pct:+.1f}%)"]
  values = [actual, simulated]
  colors = ["#0284c7", "#0f766e" if diff >= 0 else "#dc2626"]
  bars = ax.bar(labels, values, color=colors, width=0.5)

  for bar, val in zip(bars, values):
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        val * 1.015,
        money(val),
        ha="center",
        va="bottom",
        fontweight="bold",
        fontsize=10.5,
        color="#0f172a",
    )

  ax.set_title(
      f"Sales Scenario Simulation — {region} Region ({pct:+.1f}%)",
      fontweight="bold",
      pad=14,
      color="#0f172a",
  )
  ax.set_ylabel("Revenue")
  ax.set_ylim(0, max(values) * 1.18 if max(values) > 0 else 1)
  ax.grid(axis="y", linestyle="--", alpha=0.3)
  ax.spines["top"].set_visible(False)
  ax.spines["right"].set_visible(False)
  _format_axis_numbers(ax.yaxis)

  fig.text(
      0.5,
      0.01,
      f"Actual: {money(actual)}   |   Simulated: {money(simulated)}   |   "
      f"Difference: {diff:+,.2f} ({pct:+.1f}%) — Simulation only; dataset unchanged.",
      ha="center",
      fontsize=9.2,
      color="#475569",
  )
  fig.tight_layout(rect=[0, 0.05, 1, 1])

  if save_path is not None:
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
  if show:
    plt.show()
  else:
    plt.close(fig)
  return fig


def generate_business_report(
    df: pd.DataFrame,
    report: dict[str, int],
    output_dir: Path,
    csv_name: str,
    sim: dict[str, float | str] | None = None,
) -> Path:
  """Generate a portable HTML business report with inline PNG charts."""
  kpis = compute_kpis(df)
  category = grouped_sales(df, "Category")
  region = grouped_sales(df, "Region")
  payment = grouped_sales(df, "Payment_Mode")
  top_products = grouped_sales(df, "Product").head(10)

  def chart_src(filename: str) -> str:
    """Embed generated chart data so the report travels without its PNG files."""
    path = output_dir / filename
    if not path.is_file():
      return filename
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{payload}"

  def _rows_html(series: pd.Series) -> str:
    if series.empty:
      return "<tr><td colspan='2'>No matching records</td></tr>"
    return "\n".join(
        f"<tr><td>{html.escape(str(k))}</td><td class='num'>{money(v)}</td></tr>"
        for k, v in series.items()
    )

  cleaning_rows = "\n".join(
      f"<tr><td>{html.escape(str(k))}</td><td class='num'>{int(v):,}</td></tr>"
      for k, v in report.items()
  )

  sim_block = ""
  if sim is not None:
    sim_block = f"""
    <section>
      <h2>Sales Scenario Simulation — {html.escape(str(sim['region']))}</h2>
      <table>
        <tr><th>Metric</th><th class="num">Value</th></tr>
        <tr><td>Actual Sales</td><td class="num">{money(float(sim['actual']))}</td></tr>
        <tr><td>Simulated Sales ({float(sim['pct_change']):+.1f}%)</td><td class="num">{money(float(sim['simulated']))}</td></tr>
        <tr><td>Difference</td><td class="num">{float(sim['difference']):+,.2f}</td></tr>
      </table>
      <img src="{chart_src('08_scenario_simulation.png')}" alt="Scenario Simulation Chart">
    </section>
    """

  doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Smart Sales Analyzers — Business Report</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 32px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
    .container {{ max-width: 980px; margin: 0 auto; background: #ffffff; padding: 36px; border-radius: 12px; box-shadow: 0 4px 20px rgba(15, 23, 42, 0.06); }}
    h1 {{ margin-top: 0; color: #0369a1; }}
    h2 {{ border-bottom: 2px solid #e2e8f0; padding-bottom: 6px; margin-top: 32px; color: #0f172a; }}
    .meta {{ color: #64748b; font-size: 14px; margin-bottom: 24px; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin: 20px 0; }}
    .card {{ background: #f0f9ff; border: 1px solid #bae6fd; border-radius: 10px; padding: 14px 16px; }}
    .card .label {{ font-size: 12px; font-weight: 600; color: #0369a1; text-transform: uppercase; letter-spacing: 0.04em; }}
    .card .value {{ font-size: 22px; font-weight: 700; margin-top: 6px; color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; margin: 14px 0; }}
    th, td {{ border-bottom: 1px solid #e2e8f0; padding: 9px 12px; text-align: left; }}
    th {{ background: #f1f5f9; font-weight: 600; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    img {{ width: 100%; max-width: 900px; height: auto; border: 1px solid #e2e8f0; border-radius: 8px; margin: 12px 0; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Smart Sales Analyzers — Business Report</h1>
    <div class="meta">Source dataset: <strong>{html.escape(csv_name)}</strong> &bull; Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}</div>

    <div class="kpis">
      <div class="card"><div class="label">Total Revenue</div><div class="value">{money(kpis['Total Revenue'])}</div></div>
      <div class="card"><div class="label">Units Sold</div><div class="value">{kpis['Units Sold']:,}</div></div>
      <div class="card"><div class="label">Unique Orders</div><div class="value">{kpis['Unique Orders']:,}</div></div>
      <div class="card"><div class="label">Average Order Value</div><div class="value">{money(kpis['Average Order Value'])}</div></div>
    </div>

    <section>
      <h2>Executive Dashboard Overview</h2>
      <img src="{chart_src('02_kpi_dashboard_overview.png')}" alt="Executive Dashboard Overview">
    </section>

    <section>
      <h2>Data Cleaning Summary</h2>
      <table>
        <tr><th>Check</th><th class="num">Result</th></tr>
        {cleaning_rows}
      </table>
    </section>

    <section>
      <h2>Revenue by Category</h2>
      <table><tr><th>Category</th><th class="num">Revenue</th></tr>{_rows_html(category)}</table>
      <img src="{chart_src('03_revenue_by_category.png')}" alt="Revenue by Category">
    </section>

    <section>
      <h2>Revenue by Region</h2>
      <table><tr><th>Region</th><th class="num">Revenue</th></tr>{_rows_html(region)}</table>
      <img src="{chart_src('04_revenue_by_region.png')}" alt="Revenue by Region">
    </section>

    <section>
      <h2>Top 10 Products by Revenue</h2>
      <table><tr><th>Product</th><th class="num">Revenue</th></tr>{_rows_html(top_products)}</table>
      <img src="{chart_src('05_top_10_products.png')}" alt="Top 10 Products">
    </section>

    <section>
      <h2>Monthly Sales Trend</h2>
      <img src="{chart_src('06_monthly_sales_trend.png')}" alt="Monthly Sales Trend">
    </section>

    <section>
      <h2>Revenue by Payment Mode</h2>
      <table><tr><th>Payment Method</th><th class="num">Revenue</th></tr>{_rows_html(payment)}</table>
      <img src="{chart_src('07_revenue_by_payment_mode.png')}" alt="Revenue by Payment Mode">
    </section>

    {sim_block}
  </div>
</body>
</html>
"""
  report_path = output_dir / "business_report.html"
  report_path.write_text(doc, encoding="utf-8")
  return report_path


def save_all_reports(
    df: pd.DataFrame,
    report: dict[str, int],
    output_dir: Path,
    csv_name: str = "synthetic_retail_sales.csv",
    sim_region: str | None = None,
    sim_pct: float = 15.0,
    show_charts: bool = False,
) -> list[Path]:
  """Export cleaned CSV, cleaning report, all PNG charts, and downloadable HTML report."""
  saved_files: list[Path] = []

  cleaned_path = output_dir / "cleaned_sales_data.csv"
  df.to_csv(cleaned_path, index=False)
  saved_files.append(cleaned_path)

  report_path = output_dir / "cleaning_report.csv"
  pd.DataFrame([report]).to_csv(report_path, index=False)
  saved_files.append(report_path)

  if df.empty:
    print("Warning: Filtered dataset is empty; skipping chart generation.")
    return saved_files

  overview = output_dir / "02_kpi_dashboard_overview.png"
  make_dashboard_overview(df, overview, show=show_charts)
  saved_files.append(overview)

  cat_chart = output_dir / "03_revenue_by_category.png"
  make_bar(
      grouped_sales(df, "Category").head(12),
      "Revenue by Category",
      "Category",
      horizontal=True,
      color="#0284c7",
      save_path=cat_chart,
      show=show_charts,
  )
  saved_files.append(cat_chart)

  reg_chart = output_dir / "04_revenue_by_region.png"
  make_bar(
      grouped_sales(df, "Region"),
      "Revenue by Region",
      "Region",
      color="#0f766e",
      save_path=reg_chart,
      show=show_charts,
  )
  saved_files.append(reg_chart)

  prod_chart = output_dir / "05_top_10_products.png"
  make_bar(
      grouped_sales(df, "Product").head(10),
      "Top 10 Products by Revenue",
      "Product",
      horizontal=True,
      color="#4338ca",
      save_path=prod_chart,
      show=show_charts,
  )
  saved_files.append(prod_chart)

  month_chart = output_dir / "06_monthly_sales_trend.png"
  make_line(
      df.groupby("Month")["Sales"].sum().sort_index(),
      "Monthly Sales Trend",
      save_path=month_chart,
      show=show_charts,
  )
  saved_files.append(month_chart)

  pay_chart = output_dir / "07_revenue_by_payment_mode.png"
  make_bar(
      grouped_sales(df, "Payment_Mode"),
      "Revenue by Payment Method",
      "Payment Method",
      color="#b45309",
      save_path=pay_chart,
      show=show_charts,
  )
  saved_files.append(pay_chart)

  sim_data = None
  regions = sorted(df["Region"].astype(str).unique())
  chosen_region = (
      sim_region
      if (sim_region and sim_region in regions)
      else ("South" if "South" in regions else regions[0])
  )
  sim_data = simulate_region_sales(df, chosen_region, sim_pct)
  sim_chart = output_dir / "08_scenario_simulation.png"
  make_simulation_chart(sim_data, save_path=sim_chart, show=show_charts)
  saved_files.append(sim_chart)

  html_report = generate_business_report(
      df, report, output_dir, csv_name=csv_name, sim=sim_data
  )
  saved_files.append(html_report)

  return saved_files


def query_sales_data(question: str, df: pd.DataFrame) -> dict[str, object]:
  """Answer natural-language sales questions reliably with clear fallback guidance."""
  q = question.lower().strip()
  if not q:
    return {"message": "Please type a question first."}

  if df.empty:
    return {
        "message": (
            "No records match your current filters. Clear or widen the filters"
            " and try again."
        )
    }

  if "show" in q and ("data" in q or "rows" in q or "preview" in q):
    return {
        "message": "Preview of the first 10 cleaned rows:",
        "table": df.head(10),
    }

  # Entity-specific quick lookup (e.g., "sales in South" or "Electronics revenue")
  regions = [str(r) for r in df["Region"].dropna().unique()]
  matched_regions = [r for r in regions if r.lower() in q]
  if matched_regions and not any(w in q for w in ("compare", "all region", "by region")):
    subset = df[df["Region"].astype(str).isin(matched_regions)]
    kpis = compute_kpis(subset)
    label = ", ".join(matched_regions)
    return {
        "message": (
            f"Sales summary for {label} region:\n"
            f"Total revenue: {money(kpis['Total Revenue'])}\n"
            f"Units sold: {kpis['Units Sold']:,}\n"
            f"Unique orders: {kpis['Unique Orders']:,}\n"
            f"Average order value: {money(kpis['Average Order Value'])}"
        ),
        "table": grouped_sales(subset, "Category").rename("Revenue").to_frame(),
        "chart_series": grouped_sales(subset, "Category"),
        "chart_title": f"Revenue by Category — {label}",
        "xlabel": "Category",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": True,
    }

  categories = [str(c) for c in df["Category"].dropna().unique()]
  matched_cats = [c for c in categories if c.lower() in q]
  if matched_cats and not any(w in q for w in ("compare", "all categor", "by categor")):
    subset = df[df["Category"].astype(str).isin(matched_cats)]
    kpis = compute_kpis(subset)
    label = ", ".join(matched_cats)
    return {
        "message": (
            f"Sales summary for {label} category:\n"
            f"Total revenue: {money(kpis['Total Revenue'])}\n"
            f"Units sold: {kpis['Units Sold']:,}\n"
            f"Unique orders: {kpis['Unique Orders']:,}"
        ),
        "table": grouped_sales(subset, "Product").rename("Revenue").to_frame(),
        "chart_series": grouped_sales(subset, "Product"),
        "chart_title": f"Product Revenue — {label}",
        "xlabel": "Product",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": True,
    }

  if "region" in q or "zone" in q or "area" in q:
    values = grouped_sales(df, "Region")
    if "lowest" in q or "worst" in q or "least" in q:
      msg = f"Lowest-revenue region: {values.idxmin()} ({money(values.min())})"
    elif "highest" in q or "top" in q or "best" in q:
      msg = f"Highest-revenue region: {values.idxmax()} ({money(values.max())})"
    else:
      msg = (
          f"Top region: {values.idxmax()} ({money(values.max())}) | "
          f"Lowest region: {values.idxmin()} ({money(values.min())})"
      )
    return {
        "message": msg,
        "table": values.rename("Revenue").to_frame(),
        "chart_series": values,
        "chart_title": "Revenue by Region",
        "xlabel": "Region",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": False,
    }

  if "category" in q or "categories" in q:
    values = grouped_sales(df, "Category")
    if "lowest" in q or "worst" in q or "least" in q:
      msg = f"Lowest category: {values.idxmin()} ({money(values.min())})"
    else:
      msg = f"Top category: {values.idxmax()} ({money(values.max())})"
    return {
        "message": msg,
        "table": values.rename("Revenue").to_frame(),
        "chart_series": values,
        "chart_title": "Revenue by Category",
        "xlabel": "Category",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": True,
    }

  if "product" in q or "item" in q or "selling" in q:
    values = grouped_sales(df, "Product")
    if "lowest" in q or "worst" in q or "least" in q:
      msg = f"Lowest-revenue product: {values.idxmin()} ({money(values.min())})"
      chosen = values.tail(10)
    else:
      msg = f"Top product by revenue: {values.idxmax()} ({money(values.max())})"
      chosen = values.head(10)
    return {
        "message": msg,
        "table": chosen.rename("Revenue").to_frame(),
        "chart_series": chosen,
        "chart_title": "Product Revenue",
        "xlabel": "Product",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": True,
    }

  if "month" in q or "trend" in q or "time" in q:
    values = df.groupby("Month")["Sales"].sum().sort_index()
    return {
        "message": (
            f"Highest-sales month: {values.idxmax()} ({money(values.max())}) | "
            f"Lowest-sales month: {values.idxmin()} ({money(values.min())})"
        ),
        "table": values.rename("Revenue").to_frame(),
        "chart_series": values,
        "chart_title": "Monthly Sales Trend",
        "xlabel": "Month",
        "ylabel": "Revenue",
        "chart_type": "line",
        "horizontal": False,
    }

  if "payment" in q or "upi" in q or "cash" in q or "card" in q:
    values = grouped_sales(df, "Payment_Mode")
    return {
        "message": f"Top payment method: {values.idxmax()} ({money(values.max())})",
        "table": values.rename("Revenue").to_frame(),
        "chart_series": values,
        "chart_title": "Revenue by Payment Method",
        "xlabel": "Payment Method",
        "ylabel": "Revenue",
        "chart_type": "bar",
        "horizontal": False,
    }

  if "order" in q or "aov" in q or "average" in q:
    kpis = compute_kpis(df)
    return {
        "message": (
            f"Unique orders: {kpis['Unique Orders']:,}\n"
            f"Average order value: {money(kpis['Average Order Value'])}\n"
            f"Largest order value: {money(kpis['Largest Order Value'])}"
        )
    }

  if "quantity" in q or "units" in q or "sold" in q:
    values = df.groupby("Product")["Quantity"].sum().sort_values(ascending=False)
    return {
        "message": f"Most units sold: {values.idxmax()} ({values.max():,} units)",
        "table": values.head(10).rename("Units Sold").to_frame(),
        "chart_series": values.head(10),
        "chart_title": "Top Products by Units Sold",
        "xlabel": "Product",
        "ylabel": "Units Sold",
        "chart_type": "bar",
        "horizontal": True,
    }

  if any(w in q for w in ("total", "revenue", "sales", "earning", "income", "summary")):
    kpis = compute_kpis(df)
    return {
        "message": (
            f"Total revenue: {money(kpis['Total Revenue'])}\n"
            f"Total units sold: {kpis['Units Sold']:,}\n"
            f"Unique orders: {kpis['Unique Orders']:,}\n"
            f"Average order value: {money(kpis['Average Order Value'])}"
        )
    }

  return {
      "message": (
          "I couldn't match that question to a supported analysis.\n"
          "Try asking about: revenue, product, category, region (or a specific "
          "region like South), monthly trend, payment mode, orders/AOV, units sold, "
          "or 'show data'."
      )
  }


def print_summary(
    csv_path: Path, df: pd.DataFrame, report: dict[str, int]
) -> None:
  """Print a clean terminal summary of cleaning metrics and KPIs."""
  kpis = compute_kpis(df)
  print("=" * 72)
  print(f"{TITLE:^72}")
  print(f"{'Turn your sales data into smart insights':^72}")
  print("=" * 72)
  print(f"\nDataset: {csv_path.name}")
  print("\nData Cleaning Report:")
  for key, val in report.items():
    print(f"  - {key:<28}: {val:,}")

  print("\nKey Performance Indicators:")
  print(f"  - Total Revenue               : {money(kpis['Total Revenue'])}")
  print(f"  - Units Sold                  : {kpis['Units Sold']:,}")
  print(f"  - Unique Orders               : {kpis['Unique Orders']:,}")
  print(f"  - Average Order Value         : {money(kpis['Average Order Value'])}")
  print(f"  - Largest Order Value         : {money(kpis['Largest Order Value'])}")

  print("\nRevenue by Category:")
  for cat, val in grouped_sales(df, "Category").items():
    print(f"  - {cat:<28}: {money(val)}")

  print("\nRevenue by Region:")
  for reg, val in grouped_sales(df, "Region").items():
    print(f"  - {reg:<28}: {money(val)}")


def interactive_cli(df: pd.DataFrame, output_dir: Path) -> None:
  """Run a simple terminal menu for exploring the cleaned dataset."""
  while True:
    print("\n" + "-" * 72)
    print("Choose an option:")
    print("  1. Top 10 Products by Revenue")
    print("  2. Revenue by Category")
    print("  3. Revenue by Region")
    print("  4. Revenue by Payment Method")
    print("  5. Sales Scenario Simulation (Region % change)")
    print("  6. Ask a Custom Question")
    print("  0. Exit")
    choice = input("\nEnter choice (0-6): ").strip()

    if choice == "0":
      print("Exiting Smart Sales Analyzers. Goodbye!")
      break
    elif choice == "1":
      print("\nTop 10 Products by Revenue:")
      print(grouped_sales(df, "Product").head(10).map(money).to_string())
    elif choice == "2":
      print("\nRevenue by Category:")
      print(grouped_sales(df, "Category").map(money).to_string())
    elif choice == "3":
      print("\nRevenue by Region:")
      print(grouped_sales(df, "Region").map(money).to_string())
    elif choice == "4":
      print("\nRevenue by Payment Method:")
      print(grouped_sales(df, "Payment_Mode").map(money).to_string())
    elif choice == "5":
      regions = sorted(df["Region"].astype(str).unique())
      print("Available regions:", ", ".join(regions))
      region = input("Enter region name: ").strip()
      if region not in regions:
        print(f"Region '{region}' not found. Choose from: {', '.join(regions)}")
        continue
      try:
        pct = float(input("Enter % change (e.g., 15 or -10): ").strip())
        sim = simulate_region_sales(df, region, pct)
      except ValueError as exc:
        print(f"Invalid percentage change: {exc}")
        continue
      print(f"\nScenario for {sim['region']} ({sim['pct_change']:+.1f}%):")
      print(f"  Actual revenue   : {money(float(sim['actual']))}")
      print(f"  Simulated revenue: {money(float(sim['simulated']))}")
      print(f"  Difference       : {float(sim['difference']):+,.2f}")
      sim_path = output_dir / "08_scenario_simulation.png"
      make_simulation_chart(sim, save_path=sim_path, show=False)
      print(f"  Saved chart to   : {sim_path}")
    elif choice == "6":
      question = input("\nAsk a question: ").strip()
      res = query_sales_data(question, df)
      print("\n" + str(res["message"]))
      table = res.get("table")
      if isinstance(table, pd.DataFrame):
        print()
        print(table.to_string())
    else:
      print("Invalid option. Please enter a number from 0 to 6.")


def parse_args() -> argparse.Namespace:
  parser = argparse.ArgumentParser(
      description="Smart Sales Analyzers — Python-only retail sales analysis."
  )
  parser.add_argument("--csv", type=str, default=None, help="Path to UTF-8 CSV file.")
  parser.add_argument("--output-dir", type=Path, default=None, help="Write this run to a separate output directory.")
  parser.add_argument(
      "--report-only",
      action="store_true",
      help="Generate summary, CSVs, charts, and HTML report without menu.",
  )
  parser.add_argument("--region", nargs="*", default=None, help="Filter by region(s).")
  parser.add_argument("--category", nargs="*", default=None, help="Filter by category/categories.")
  parser.add_argument("--payment", nargs="*", default=None, help="Filter by payment mode(s).")
  parser.add_argument("--simulate-region", type=str, default=None, help="Region for simulation chart.")
  parser.add_argument("--simulate-pct", type=float, default=15.0, help="Percentage change for simulation.")
  return parser.parse_args()


def main() -> int:
  args = parse_args()
  if args.report_only:
    matplotlib.use("Agg")

  try:
    csv_path = find_csv_path(args.csv)
    raw, sales_df, cleaning_report, audit = load_and_clean_with_audit(csv_path)
  except Exception as exc:
    print(f"ERROR: Dataset could not be loaded.\nReason: {exc}", file=sys.stderr)
    return 1

  active_df = filter_dataframe(
      sales_df,
      regions=args.region,
      categories=args.category,
      payments=args.payment,
  )
  if active_df.empty:
    print("ERROR: No rows match the selected filters.", file=sys.stderr)
    return 1

  regions = sorted(active_df["Region"].astype(str).unique())
  if args.simulate_region and args.simulate_region not in regions:
    print("ERROR: Simulation region not found in filtered data.", file=sys.stderr)
    return 1
  try:
    simulate_region_sales(active_df, args.simulate_region or ("South" if "South" in regions else regions[0]), args.simulate_pct)
  except ValueError as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    return 1

  output_dir = args.output_dir.expanduser().resolve() if args.output_dir else get_output_dir()
  if csv_path.resolve() in {
      output_dir / "cleaned_sales_data.csv", output_dir / "cleaning_report.csv",
      output_dir / "quality_audit.csv", output_dir / "run_manifest.json",
  }:
    print("ERROR: Input CSV overlaps an output file. Choose another --output-dir.", file=sys.stderr)
    return 1
  output_dir.mkdir(parents=True, exist_ok=True)
  print_summary(csv_path, active_df, cleaning_report)
  saved = save_all_reports(
      active_df,
      cleaning_report,
      output_dir,
      csv_name=csv_path.name,
      sim_region=args.simulate_region,
      sim_pct=args.simulate_pct,
      show_charts=False,
  )
  audit_path = output_dir / "quality_audit.csv"
  audit.to_csv(audit_path, index=False)
  saved.append(audit_path)
  manifest_path = output_dir / "run_manifest.json"
  manifest = {
      "source_file": csv_path.name,
      "source_sha256": raw.attrs["source_sha256"],
      "input_quality": cleaning_report,
      "filters": {"region": args.region, "category": args.category, "payment_mode": args.payment},
      "exported_rows": len(active_df),
      "quality_audit_scope": "entire input before filters",
      "scenario": {
          "region": args.simulate_region or ("South" if "South" in regions else regions[0]),
          "percentage_change": args.simulate_pct,
      },
      "output_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in saved},
      "outputs": [path.name for path in saved] + [manifest_path.name],
  }
  manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
  saved.append(manifest_path)
  print(f"\nSaved {len(saved)} output files to: {output_dir}")
  for file_path in saved:
    print(f"  - {file_path.name}")

  if not args.report_only and sys.stdin.isatty():
    interactive_cli(active_df, output_dir)
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
