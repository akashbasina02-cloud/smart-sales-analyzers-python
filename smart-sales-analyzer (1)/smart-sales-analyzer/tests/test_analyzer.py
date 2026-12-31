"""Automated edge-case tests for Smart Sales Analyzers.

Run with:
    python -m unittest discover -s tests -v
"""

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from smart_sales_analyzer import (
    compute_kpis,
    generate_business_report,
    filter_dataframe,
    load_and_clean,
    query_sales_data,
    simulate_region_sales,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = PROJECT_ROOT / "data" / "synthetic_retail_sales.csv"


class TestSmartSalesAnalyzer(unittest.TestCase):
  @classmethod
  def setUpClass(cls) -> None:
    _, cls.df, cls.report = load_and_clean(SAMPLE_CSV)

  def test_sample_csv_cleaning_report(self) -> None:
    self.assertEqual(self.report["Original rows"], 5025)
    self.assertEqual(self.report["Duplicate rows removed"], 25)
    self.assertEqual(self.report["Invalid rows removed"], 15)
    self.assertEqual(self.report["Cleaned rows"], 4985)
    self.assertEqual(self.report["Missing Sales estimated"], 10)
    self.assertEqual(self.report["Missing text values filled"], 30)

  def test_missing_columns_raises_value_error(self) -> None:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as tmp:
      tmp.write("Order_ID,Product\nORD1,Phone\n")
      tmp_path = Path(tmp.name)
    try:
      with self.assertRaises(ValueError):
        load_and_clean(tmp_path)
    finally:
      tmp_path.unlink(missing_ok=True)

  def test_all_invalid_rows_raises_value_error(self) -> None:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as tmp:
      tmp.write(
          "Order_ID,Order_Date,Product,Category,Region,Quantity,Unit_Price,Sales,Payment_Mode\n"
          "ORD1,bad-date,Phone,Electronics,South,-2,100,-200,Cash\n"
      )
      tmp_path = Path(tmp.name)
    try:
      with self.assertRaises(ValueError):
        load_and_clean(tmp_path)
    finally:
      tmp_path.unlink(missing_ok=True)

  def test_empty_filter_handled_safely(self) -> None:
    empty = filter_dataframe(self.df, regions=["NonExistentRegion"])
    self.assertTrue(empty.empty)
    kpis = compute_kpis(empty)
    self.assertEqual(kpis["Total Revenue"], 0.0)
    self.assertEqual(kpis["Unique Orders"], 0)
    res = query_sales_data("total revenue", empty)
    self.assertIn("No records match", str(res["message"]))

  def test_valid_filters_narrow_dataset(self) -> None:
    sub = filter_dataframe(self.df, regions=["South"], categories=["Electronics"])
    self.assertFalse(sub.empty)
    self.assertTrue((sub["Region"] == "South").all())
    self.assertTrue((sub["Category"] == "Electronics").all())

  def test_transparent_simulation(self) -> None:
    sim = simulate_region_sales(self.df, "South", 15.0)
    self.assertEqual(sim["region"], "South")
    self.assertEqual(sim["pct_change"], 15.0)
    self.assertAlmostEqual(float(sim["simulated"]), float(sim["actual"]) * 1.15, places=2)
    self.assertAlmostEqual(
        float(sim["difference"]), float(sim["simulated"]) - float(sim["actual"]), places=2
    )

  def test_qa_entity_and_fallback(self) -> None:
    res_south = query_sales_data("sales in South", self.df)
    self.assertIn("South", str(res_south["message"]))
    res_show = query_sales_data("show sales data", self.df)
    self.assertIsInstance(res_show.get("table"), pd.DataFrame)
    res_unknown = query_sales_data("what is the weather on mars", self.df)
    self.assertIn("couldn't match", str(res_unknown["message"]).lower())
    res_empty = query_sales_data("   ", self.df)
    self.assertIn("type a question", str(res_empty["message"]).lower())


  def test_report_embeds_generated_chart_pngs(self) -> None:
    import base64

    pixel = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jM1sAAAAASUVORK5CYII="
    )
    names = [
        "02_kpi_dashboard_overview.png",
        "03_revenue_by_category.png",
        "04_revenue_by_region.png",
        "05_top_10_products.png",
        "06_monthly_sales_trend.png",
        "07_revenue_by_payment_mode.png",
        "08_scenario_simulation.png",
    ]
    with tempfile.TemporaryDirectory() as folder:
      out = Path(folder)
      for name in names:
        (out / name).write_bytes(pixel)
      sim = simulate_region_sales(self.df, "South", 15.0)
      report_path = generate_business_report(self.df, self.report, out, "sample.csv", sim)
      result = report_path.read_text(encoding="utf-8")
      self.assertEqual(result.count("data:image/png;base64,"), len(names))
      for name in names:
        self.assertNotIn(f'src="{name}"', result)


if __name__ == "__main__":
  unittest.main()
