import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
from openpyxl import Workbook

from advanced_sales import (combine_sources, monthly_sales, normalize_excel,
                            product_segments, robust_anomalies, rolling_forecast)
from smart_sales_analyzer import REQUIRED_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/synthetic_retail_sales.csv"


class AdvancedSalesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def row(self, order="0001", date="2025-01-01", value=10):
        return [order, date, "Widget", "Test", "North", 1, value, value, "Cash"]

    def csv(self, name, rows):
        path = self.root / name
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(REQUIRED_COLUMNS)
            writer.writerows(rows)
        return path

    def xlsx(self, name, rows):
        path = self.root / name
        wb = Workbook()
        wb.active.append(REQUIRED_COLUMNS)
        for row in rows:
            wb.active.append(row)
        wb.save(path)
        return path

    def test_cross_source_overlaps_and_distinct_line_items(self):
        a = self.csv("a.csv", [self.row(), self.row(value=20)])
        b = self.csv("b.csv", [self.row(), self.row(order="0002")])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            combine_sources([a, b])
        data, reports, duplicates = combine_sources([a, b], "drop")
        self.assertEqual(len(data), 3)
        self.assertEqual(duplicates, 1)
        self.assertEqual(reports[1]["retained"], 1)
        self.assertEqual(set(data.Order_ID), {"0001", "0002"})
        self.assertEqual(data.Sales.sum(), 40)

    def test_duplicate_input_hash_rejected(self):
        a = self.csv("a.csv", [self.row()])
        b = self.root / "b.csv"
        b.write_bytes(a.read_bytes())
        with self.assertRaisesRegex(ValueError, "same source"):
            combine_sources([a, b])

    def test_excel_support_and_source_hash(self):
        a = self.csv("a.csv", [self.row()])
        b = self.xlsx("b.xlsx", [self.row("0002", "2025-02-01")])
        df, sources, dropped = combine_sources([a, b])
        self.assertEqual(df.Order_ID.tolist(), ["0001", "0002"])
        self.assertEqual(dropped, 0)
        self.assertEqual(sources[1]["sha256"], hashlib.sha256(b.read_bytes()).hexdigest())

    def test_excel_rejects_formula_and_numeric_identifier(self):
        b = self.xlsx("bad.xlsx", [self.row(value="=1+1")])
        with self.assertRaisesRegex(ValueError, "Formula"):
            normalize_excel(b, self.root / "bad.csv")
        b = self.xlsx("numeric.xlsx", [self.row(order=1)])
        with self.assertRaisesRegex(ValueError, "must use text"):
            normalize_excel(b, self.root / "numeric.csv")

    def test_gap_requires_confirmation(self):
        a = self.csv("a.csv", [self.row(date="2025-01-01"),
                               self.row(date="2025-03-01")])
        df, _, _ = combine_sources([a])
        with self.assertRaisesRegex(ValueError, "Unobserved months"):
            monthly_sales(df)
        self.assertEqual(monthly_sales(df, True).tolist(), [10, 0, 10])

    def test_no_future_leakage_and_validation_selection(self):
        index = pd.period_range("2025-01", periods=12, freq="M")
        first = pd.Series([float(n) for n in range(1, 13)], index=index)
        changed = first.copy()
        changed.iloc[9:] *= 100
        pred_a, report_a = rolling_forecast(first)
        pred_b, report_b = rolling_forecast(changed)
        self.assertEqual(report_a["selected_model"], report_b["selected_model"])
        pd.testing.assert_frame_equal(pred_a[pred_a.phase == "validation"],
                                      pred_b[pred_b.phase == "validation"])
        pd.testing.assert_series_equal(pred_a.loc[pred_a.month.eq("2025-10"), "prediction"],
                                       pred_b.loc[pred_b.month.eq("2025-10"), "prediction"])
        self.assertEqual(report_a["selected_test"]["n_months"], 3)
        self.assertAlmostEqual(report_a["test"]["trend"]["mae"], 0, places=9)

    def test_insufficient_months_and_zero_denominator(self):
        index = pd.period_range("2025-01", periods=9, freq="M")
        with self.assertRaisesRegex(ValueError, "at least"):
            rolling_forecast(pd.Series(np.zeros(8), index=index[:8]))
        _, report = rolling_forecast(pd.Series(np.zeros(9), index=index))
        self.assertIsNone(report["selected_test"]["wape_pct"])
        self.assertEqual(report["selected_model"], "naive")

    def test_anomaly_zero_dispersion_and_small_groups(self):
        df = pd.DataFrame([{
            "Order_ID": str(i), "Order_Date": pd.Timestamp("2025-01-01"),
            "Category": "Large" if i < 11 else "Small", "Product": "A",
            "Sales": 99 if i in [10, 11] else 10, "source_number": 1
        } for i in range(12)])
        flags = robust_anomalies(df)
        self.assertEqual(flags.order_id.tolist(), ["10"])
        self.assertEqual(flags.method.tolist(), ["zero_dispersion"])

    def test_abc_segments_reconcile(self):
        df = pd.DataFrame({"Category": ["A"]*4, "Product": list("abcd"),
                           "Sales": [80., 15., 4., 1.]})
        result = product_segments(df)
        self.assertEqual(result.segment.tolist(), ["A", "B", "C", "C"])
        self.assertAlmostEqual(result.share_pct.sum(), 100.)

    def test_real_cli_outputs(self):
        out = self.root / "output"
        cmd = [sys.executable, str(ROOT / "advanced_sales.py"),
               "--input", str(SAMPLE), "--out", str(out)]
        completed = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads((out / "intelligence_report.json").read_text())
        self.assertEqual(report["total_rows"], 4985)
        self.assertEqual(report["forecast"]["selected_model"], "mean_3")
        self.assertAlmostEqual(report["forecast"]["selected_test"]["wape_pct"], 10.614645, places=5)
        self.assertEqual(report["flagged_rows"], 181)
        self.assertEqual(report["products"], 12)
        for name, digest in report["files"].items():
            self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), digest)
        retry = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(retry.returncode, 2)
        self.assertIn("new or empty", retry.stderr)


if __name__ == "__main__":
    unittest.main()
