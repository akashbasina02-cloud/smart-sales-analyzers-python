"""Automated edge-case tests for Smart Sales Analyzers.

Run with:
    python -m unittest discover -s tests -v
"""

from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

from smart_sales_analyzer import (
    compute_kpis,
    generate_business_report,
    filter_dataframe,
    load_and_clean,
    load_and_clean_with_audit,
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


class TestQualityAudit(unittest.TestCase):
  HEADER = "Order_ID,Order_Date,Product,Category,Region,Quantity,Unit_Price,Sales,Payment_Mode\n"
  GOOD = "0001,2025-01-01,NA,,South,2,10,,Cash"

  def read_fixture(self, data: str):
    with tempfile.TemporaryDirectory() as directory:
      source = Path(directory) / "input.csv"
      source.write_text(data, encoding="utf-8")
      return load_and_clean_with_audit(source)

  def test_sample_audit_reconciliation_and_source_hash(self):
    raw, cleaned, report, audit = load_and_clean_with_audit(SAMPLE_CSV)
    self.assertEqual(raw.attrs["source_sha256"], hashlib.sha256(SAMPLE_CSV.read_bytes()).hexdigest())
    self.assertEqual(audit["source_record"].tolist(), list(range(1, 5026)))
    self.assertEqual(audit["disposition"].value_counts().to_dict(),
                     {"accepted": 4985, "duplicate": 25, "rejected": 15})
    self.assertEqual(int(audit["sales_estimated"].sum()), 10)
    self.assertEqual(int(audit["optional_text_fills"].sum()), 30)
    self.assertEqual(sum(report[key] for key in ["Duplicate rows removed", "Invalid rows removed", "Cleaned rows"]),
                     len(raw))
    self.assertEqual(len(cleaned), 4985)

  def test_preserves_id_and_nonempty_na_text(self):
    _, df, report, audit = self.read_fixture(self.HEADER + self.GOOD + "\n")
    self.assertEqual(df.iloc[0]["Order_ID"], "0001")
    self.assertEqual(df.iloc[0]["Product"], "NA")
    self.assertEqual(df.iloc[0]["Category"], "Unknown")
    self.assertEqual(df.iloc[0]["Sales"], 20)
    self.assertEqual(report["Missing Sales estimated"], 1)
    self.assertTrue(audit.iloc[0]["sales_estimated"])

  def test_bad_supplied_sales_are_not_imputed(self):
    rows = [self.GOOD] + [f"ID{i},2025-01-01,Phone,Electronics,South,2,10,{bad},Cash"
                          for i, bad in enumerate(["bad", "inf", "-5", "NaN"])]
    _, df, report, audit = self.read_fixture(self.HEADER + "\n".join(rows) + "\n")
    self.assertEqual(len(df), 1)
    self.assertEqual(report["Missing Sales estimated"], 1)
    self.assertEqual(audit["disposition"].tolist(), ["accepted"] + ["rejected"] * 4)
    self.assertTrue((audit.iloc[1:]["reason"] == "invalid_sales").all())
    self.assertFalse(audit.iloc[1:]["sales_estimated"].any())

  def test_audit_records_exact_duplicate_and_multiple_rejection_reasons(self):
    rows = [self.GOOD, self.GOOD, ",bad-date,,Other,East,0,-1,bad,Cash"]
    _, df, report, audit = self.read_fixture(self.HEADER + "\n".join(rows) + "\n")
    self.assertEqual(len(df), 1)
    self.assertEqual(audit["disposition"].tolist(), ["accepted", "duplicate", "rejected"])
    self.assertEqual(audit.iloc[1]["reason"], "exact_duplicate")
    self.assertEqual(set(audit.iloc[2]["reason"].split(";")),
                     {"invalid_order_date", "missing_order_id", "missing_product",
                      "invalid_quantity", "invalid_unit_price", "invalid_sales"})
    self.assertEqual(report["Original rows"], 3)

  def test_duplicate_header_rejected(self):
    with self.assertRaisesRegex(ValueError, "duplicate column"):
      self.read_fixture(self.HEADER.strip() + ", Order_ID\n" + self.GOOD + ",X\n")

  def test_malformed_records_fail_batch(self):
    for bad in ["a,b", self.GOOD + ",extra"]:
      with self.subTest(bad=bad):
        with self.assertRaisesRegex(ValueError, "CSV record 2"):
          self.read_fixture(self.HEADER + self.GOOD + "\n" + bad + "\n")

  def test_extreme_quantity_and_overflow_are_rejected(self):
    bad_rows = [
        "ID2,2025-01-01,Phone,Electronics,South,1.5,10,15,Cash",
        "ID3,2025-01-01,Phone,Electronics,South,10000000000000000,1,1,Cash",
        "ID4,2025-01-01,Phone,Electronics,South,2,1e308,,Cash",
    ]
    _, df, report, audit = self.read_fixture(self.HEADER + "\n".join([self.GOOD, *bad_rows]) + "\n")
    self.assertEqual(len(df), 1)
    self.assertEqual(report["Invalid rows removed"], 3)
    self.assertEqual(audit.iloc[1:]["reason"].tolist(), ["invalid_quantity", "invalid_quantity", "invalid_sales"])

  def test_same_order_can_have_multiple_line_items(self):
    rows = [self.GOOD, "0001,2025-01-01,Phone,Electronics,South,1,5,5,Cash"]
    _, df, report, _ = self.read_fixture(self.HEADER + "\n".join(rows) + "\n")
    self.assertEqual(report["Cleaned rows"], 2)
    self.assertEqual(compute_kpis(df)["Unique Orders"], 1)
    self.assertEqual(compute_kpis(df)["Total Revenue"], 25)


  def test_invalid_simulations_rejected(self):
    _, df, _, _ = self.read_fixture(self.HEADER + self.GOOD + "\n")
    for bad in [-101, float("nan"), float("inf")]:
      with self.subTest(change=bad), self.assertRaises(ValueError):
        simulate_region_sales(df, "South", bad)
    self.assertEqual(simulate_region_sales(df, "South", -100)["simulated"], 0)

  def test_cli_filtered_export_manifest_is_reconciled_and_hashed(self):
    rows = [
        self.GOOD,
        self.GOOD,
        "ID2,2025-01-01,Phone,Electronics,West,1,5,5,Cash",
        "ID3,bad-date,Phone,Electronics,South,1,5,5,Cash",
    ]
    with tempfile.TemporaryDirectory() as directory:
      folder = Path(directory)
      source = folder / "input.csv"
      source.write_text(self.HEADER + "\n".join(rows) + "\n", encoding="utf-8")
      output = folder / "reports"
      proc = subprocess.run(
          [sys.executable, str(PROJECT_ROOT / "smart_sales_analyzer.py"),
           "--csv", str(source), "--report-only", "--region", "South",
           "--output-dir", str(output)],
          env={**os.environ, "MPLBACKEND": "Agg", "MPLCONFIGDIR": str(folder / "mpl-cache")},
          capture_output=True, text=True, timeout=90,
      )
      self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
      manifest = json.loads((output / "run_manifest.json").read_text())
      self.assertEqual(manifest["source_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
      self.assertEqual(manifest["exported_rows"], 1)
      self.assertEqual(manifest["input_quality"]["Cleaned rows"], 2)
      self.assertEqual(len(pd.read_csv(output / "quality_audit.csv")), 4)
      self.assertEqual(len(manifest["outputs"]), 12)
      for name, sha in manifest["output_sha256"].items():
        self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), sha)
      self.assertEqual((output / "business_report.html").read_text().count("data:image/png;base64,"), 7)


if __name__ == "__main__":
  unittest.main()
