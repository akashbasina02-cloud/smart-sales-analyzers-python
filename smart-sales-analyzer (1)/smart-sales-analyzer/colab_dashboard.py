"""SMART SALES ANALYZERS — Interactive Colab / Jupyter Dashboard

Run in Google Colab or Jupyter Notebook:
    %run colab_dashboard.py

Features:
- Global Region, Category, and Payment Mode filters that dynamically update
  every KPI card, table, chart, simulation, and Q&A response.
- Interactive product comparison selector.
- Transparent sales scenario simulation (Actual, Simulated, Difference, %).
- Downloadable HTML business report + PNG charts saved to outputs/.
"""

from __future__ import annotations

import pandas as pd
from smart_sales_analyzer import (
    compute_kpis,
    filter_dataframe,
    find_csv_path,
    get_output_dir,
    grouped_sales,
    load_and_clean,
    make_bar,
    make_line,
    make_simulation_chart,
    money,
    query_sales_data,
    save_all_reports,
    simulate_region_sales,
)


def _display_table(df: pd.DataFrame, numeric_col: str | None = None) -> None:
  """Display a DataFrame cleanly without requiring Jinja2."""
  from IPython.display import display

  if numeric_col and numeric_col in df.columns:
    formatted = df.copy()
    formatted[numeric_col] = formatted[numeric_col].map(
        lambda v: f"{float(v):,.2f}"
    )
    display(formatted)
  else:
    display(df)


def _show_summary(df: pd.DataFrame) -> None:
  """Display KPI cards, tables, and charts for the currently filtered data."""
  import ipywidgets as widgets
  from IPython.display import Markdown, display

  if df.empty:
    display(Markdown("**No records match your current filters.**"))
    return

  kpis = compute_kpis(df)
  metrics = [
      ("Total Revenue", money(kpis["Total Revenue"])),
      ("Units Sold", f"{kpis['Units Sold']:,}"),
      ("Unique Orders", f"{kpis['Unique Orders']:,}"),
      ("Average Order Value", money(kpis["Average Order Value"])),
  ]
  cards = widgets.HBox(
      [
          widgets.HTML(
              f"<div style='border:1px solid #cbd5e1;border-radius:10px;"
              f"padding:12px;min-width:160px;background:#eff6ff'>"
              f"<b>{label}</b><h3 style='margin:8px 0;color:#075985'>{value}</h3></div>"
          )
          for label, value in metrics
      ],
      layout=widgets.Layout(flex_flow="row wrap", gap="8px"),
  )
  display(cards)

  category = grouped_sales(df, "Category")
  region = grouped_sales(df, "Region")
  monthly = df.groupby("Month")["Sales"].sum().sort_index()

  display(Markdown("### Revenue by Category"))
  _display_table(category.rename("Revenue").to_frame(), "Revenue")
  make_bar(category.head(12), "Revenue by Category", "Category", horizontal=True)

  display(Markdown("### Revenue by Region"))
  _display_table(region.rename("Revenue").to_frame(), "Revenue")
  make_bar(region, "Revenue by Region", "Region", color="#0f766e")

  display(Markdown("### Monthly Sales Trend"))
  make_line(monthly, "Monthly Sales Trend")


def _render_question_result(question: str, df: pd.DataFrame, output) -> None:
  """Render the output of a natural-language question inside an ipywidgets Output."""
  from IPython.display import Markdown, clear_output, display

  with output:
    clear_output(wait=True)
    result = query_sales_data(question, df)
    display(Markdown(str(result["message"]).replace("\n", "  \n")))

    table = result.get("table")
    if isinstance(table, pd.DataFrame):
      numeric_col = "Revenue" if "Revenue" in table.columns else None
      _display_table(table, numeric_col)

    series = result.get("chart_series")
    if isinstance(series, pd.Series) and not series.empty:
      if result.get("chart_type") == "line":
        make_line(
            series,
            str(result["chart_title"]),
            xlabel=str(result["xlabel"]),
            ylabel=str(result["ylabel"]),
        )
      else:
        make_bar(
            series,
            str(result["chart_title"]),
            xlabel=str(result["xlabel"]),
            ylabel=str(result["ylabel"]),
            horizontal=bool(result.get("horizontal", False)),
        )


def _run_selected_analysis(choice: str, df: pd.DataFrame, result_out) -> None:
  """Render the selected dashboard analysis tab on the filtered dataset."""
  import ipywidgets as widgets
  from IPython.display import Markdown, clear_output, display

  with result_out:
    clear_output(wait=True)
    if df.empty:
      display(Markdown("**No records match your current filters.** Clear a filter above."))
      return

    if choice == "Overall Sales Summary":
      _show_summary(df)

    elif choice == "Product Analysis":
      product_list = sorted(df["Product"].dropna().astype(str).unique())
      selector = widgets.SelectMultiple(
          options=product_list,
          value=tuple(product_list[:10]),
          description="Products:",
          rows=8,
          layout=widgets.Layout(width="420px"),
      )
      prod_out = widgets.Output()
      display(Markdown("### Select products to compare (Ctrl/Cmd + click)"))
      display(selector, prod_out)

      def _update_products(_=None):
        with prod_out:
          clear_output(wait=True)
          selected = list(selector.value) if selector.value else product_list
          filtered = df.loc[df["Product"].astype(str).isin(selected)]
          values = grouped_sales(filtered, "Product")
          _display_table(values.head(12).rename("Revenue").to_frame(), "Revenue")
          make_bar(
              values.head(12),
              "Selected Products by Revenue",
              "Product",
              horizontal=True,
              color="#4338ca",
          )

      selector.observe(_update_products, names="value")
      _update_products()

    elif choice == "Category Comparison":
      values = grouped_sales(df, "Category")
      _display_table(values.rename("Revenue").to_frame(), "Revenue")
      make_bar(values, "Category Revenue Comparison", "Category")

    elif choice == "Regional Analysis":
      values = grouped_sales(df, "Region")
      _display_table(values.rename("Revenue").to_frame(), "Revenue")
      make_bar(values, "Regional Revenue Comparison", "Region", color="#0f766e")

    elif choice == "Sales Scenario Simulation":
      display(Markdown("### Simulate a sales increase or decrease"))
      regions = sorted(df["Region"].astype(str).unique())
      region_pick = widgets.Dropdown(options=regions, description="Region:")
      change_pick = widgets.IntSlider(
          value=15,
          min=-90,
          max=100,
          step=5,
          description="Change %:",
          continuous_update=False,
      )
      simulate_btn = widgets.Button(
          description="Run simulation",
          button_style="primary",
          icon="line-chart",
      )
      sim_out = widgets.Output()
      display(region_pick, change_pick, simulate_btn, sim_out)

      def _simulate(_):
        with sim_out:
          clear_output(wait=True)
          sim = simulate_region_sales(df, str(region_pick.value), int(change_pick.value))
          display(
              Markdown(
                  f"### Scenario for **{sim['region']}**\n"
                  f"- Actual sales: **{money(float(sim['actual']))}**\n"
                  f"- Simulated sales ({float(sim['pct_change']):+.1f}%): **{money(float(sim['simulated']))}**\n"
                  f"- Difference: **{float(sim['difference']):+,.2f}**\n\n"
                  "*This is a simulation only; the original dataset is unchanged.*"
              )
          )
          make_simulation_chart(sim, show=True)

      simulate_btn.on_click(_simulate)

    elif choice == "Custom Question or Filter":
      display(
          Markdown(
              "Use the **Ask a question in your own words** box below. "
              "Supported topics: revenue, product, category, region, specific "
              "region/category names, month/trend, payment, order/AOV, units sold, and show data."
          )
      )


def launch_dashboard() -> None:
  """Load data, save reports, and launch the interactive ipywidgets UI."""
  try:
    import ipywidgets as widgets
    from IPython.display import Markdown, display
  except ImportError as exc:
    raise ImportError(
        "ipywidgets and IPython are required for the interactive notebook "
        "dashboard. Run `pip install ipywidgets ipython` or use "
        "`python smart_sales_analyzer.py` for the terminal version."
    ) from exc

  output_dir = get_output_dir()
  print("=" * 72)
  print("                 SMART SALES ANALYZERS")
  print("       Turn your sales data into smart insights")
  print("=" * 72)

  try:
    csv_path = find_csv_path()
    raw_df, sales_df, cleaning_report = load_and_clean(csv_path)
  except Exception as exc:
    display(Markdown(f"## Dataset could not be loaded\n**Reason:** `{exc}`"))
    raise

  save_all_reports(sales_df, cleaning_report, output_dir, csv_name=csv_path.name, show_charts=False)

  display(
      Markdown(
          f"## Dataset loaded successfully\n"
          f"**File:** `{csv_path.name}`  \n"
          f"**Original rows:** {len(raw_df):,}  |  "
          f"**Cleaned rows:** {len(sales_df):,}  |  "
          f"**Columns:** {len(raw_df.columns)}"
      )
  )
  display(Markdown("### Data cleaning report"))
  display(pd.DataFrame(list(cleaning_report.items()), columns=["Check", "Result"]))

  # Global live filters
  region_filter = widgets.SelectMultiple(
      options=sorted(sales_df["Region"].astype(str).unique()),
      description="Regions:",
      rows=4,
  )
  category_filter = widgets.SelectMultiple(
      options=sorted(sales_df["Category"].astype(str).unique()),
      description="Categories:",
      rows=4,
  )
  payment_filter = widgets.SelectMultiple(
      options=sorted(sales_df["Payment_Mode"].astype(str).unique()),
      description="Payments:",
      rows=4,
  )
  display(Markdown("### Global Filters (leave empty to include all)"))
  display(widgets.HBox([region_filter, category_filter, payment_filter]))

  def _active_df() -> pd.DataFrame:
    return filter_dataframe(
        sales_df,
        regions=list(region_filter.value) or None,
        categories=list(category_filter.value) or None,
        payments=list(payment_filter.value) or None,
    )

  analysis_options = [
      "Overall Sales Summary",
      "Product Analysis",
      "Category Comparison",
      "Regional Analysis",
      "Sales Scenario Simulation",
      "Custom Question or Filter",
  ]
  analysis_dropdown = widgets.Dropdown(
      options=analysis_options,
      value=analysis_options[0],
      description="Explore:",
      layout=widgets.Layout(width="420px"),
  )
  run_button = widgets.Button(
      description="Analyze selected option",
      button_style="primary",
      icon="bar-chart",
  )
  analysis_output = widgets.Output()

  run_button.on_click(
      lambda _: _run_selected_analysis(
          analysis_dropdown.value, _active_df(), analysis_output
      )
  )

  display(Markdown("## Explore your sales data"))
  display(widgets.HBox([analysis_dropdown, run_button]))
  display(analysis_output)

  chat_box = widgets.Text(
      placeholder="e.g. Which product generated the highest revenue?",
      description="Ask:",
      layout=widgets.Layout(width="75%"),
  )
  chat_button = widgets.Button(
      description="Ask", button_style="info", icon="comment"
  )
  chat_output = widgets.Output()

  def _on_ask(_):
    _render_question_result(chat_box.value, _active_df(), chat_output)
    chat_box.value = ""

  chat_button.on_click(_on_ask)
  display(Markdown("### Ask a question in your own words"))
  display(widgets.HBox([chat_box, chat_button]))
  display(chat_output)
  print(f"\nReports & screenshots saved to: {output_dir}")


if __name__ == "__main__":
  launch_dashboard()
