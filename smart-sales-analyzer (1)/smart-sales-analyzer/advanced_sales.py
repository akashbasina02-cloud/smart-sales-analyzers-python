"""Reproducible retail intelligence: multi-file ingestion, forecasting and anomaly triage."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, date
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
import pandas as pd

from smart_sales_analyzer import REQUIRED_COLUMNS, load_and_clean_with_audit

TEXT_COLUMNS = {"Order_ID", "Product", "Category", "Region", "Payment_Mode"}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_excel(source: Path, destination: Path) -> None:
    """Convert a single-sheet XLSX to strict CSV without interpreting formulas."""
    from openpyxl import load_workbook

    workbook = load_workbook(source, read_only=True, data_only=False)
    try:
        if len(workbook.sheetnames) != 1:
            raise ValueError("XLSX must have exactly one worksheet; export the desired sheet first.")
        sheet = workbook.active
        rows = iter(sheet.iter_rows())
        header = next(rows, ())
        names = [str(cell.value).strip() if cell.value is not None else "" for cell in header]
        if not names or "" in names or len(set(names)) != len(names):
            raise ValueError("XLSX has a blank or duplicate column name.")
        with destination.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(names)
            for cells in rows:
                if all(cell.value is None for cell in cells):
                    continue
                converted = []
                for name, cell in zip(names, cells):
                    value = cell.value
                    if cell.data_type in {"f", "e"}:
                        raise ValueError("Formula and error cells are unsupported; provide literal values.")
                    if value is None:
                        converted.append("")
                    elif isinstance(value, bool) or (name in TEXT_COLUMNS and not isinstance(value, str)):
                        raise ValueError(f"XLSX {name} must use text for identifiers/categories and no booleans.")
                    elif isinstance(value, datetime):
                        if value.time() != datetime.min.time():
                            raise ValueError("Date cells must not contain a time.")
                        converted.append(value.date().isoformat())
                    elif isinstance(value, date):
                        converted.append(value.isoformat())
                    elif isinstance(value, (str, int, float)):
                        converted.append(str(value))
                    else:
                        raise ValueError(f"Unsupported XLSX cell type for {name}.")
                writer.writerow(converted)
    finally:
        workbook.close()


def combine_sources(paths: list[Path], overlap: str = "error") -> tuple[pd.DataFrame, list[dict], int]:
    """Clean separately; reject cross-source overlaps unless the caller opts to drop them.

    Equality means the normalized required business fields, not merely the order
    identifier. Source hashes detect repeated files; records from the first source
    win only in explicit drop mode. Extra fields are not used for cross-source
    equivalence because they may differ by ingestion system.
    """
    if overlap not in {"error", "drop"}:
        raise ValueError("overlap must be error or drop")
    if not paths:
        raise ValueError("Provide at least one input source.")
    seen_hashes, seen_records = set(), set()
    frames, reports = [], []
    dropped = 0
    with tempfile.TemporaryDirectory() as temp:
        for idx, path in enumerate(paths, 1):
            path = Path(path)
            digest = sha256(path)
            if digest in seen_hashes:
                raise ValueError("The same source content was supplied more than once.")
            seen_hashes.add(digest)
            extension = path.suffix.lower()
            ingest = path
            if extension == ".xlsx":
                ingest = Path(temp) / f"source-{idx}.csv"
                normalize_excel(path, ingest)
            elif extension != ".csv":
                raise ValueError("Only CSV and single-sheet XLSX are supported.")
            _, cleaned, report, _ = load_and_clean_with_audit(ingest)
            rows = list(cleaned[REQUIRED_COLUMNS].itertuples(index=False, name=None))
            keep = [key not in seen_records for key in rows]
            count = len(keep) - sum(keep)
            if count and overlap == "error":
                raise ValueError(f"Source {idx} overlaps {count} normalized records from earlier files; "
                                 "use --overlap drop only after reviewing overlap policy.")
            seen_records.update(rows)
            dropped += count
            data = cleaned.loc[keep].copy()
            data["source_number"] = idx
            frames.append(data)
            reports.append({"source": idx, "name": path.name, "sha256": digest,
                            "input_quality": report, "cross_source_overlap": count,
                            "retained": len(data)})
    result = pd.concat(frames, ignore_index=True)
    if not np.isfinite(result.Sales.sum()):
        raise ValueError("Combined revenue exceeds supported finite range.")
    return result, reports, dropped


def monthly_sales(df: pd.DataFrame, zero_missing: bool = False) -> pd.Series:
    """Aggregate observed transactions, rejecting gaps unless explicitly zero-filled."""
    grouped = df.groupby(df.Order_Date.dt.to_period("M")).Sales.sum().sort_index()
    index = pd.period_range(grouped.index[0], grouped.index[-1], freq="M")
    missing = index.difference(grouped.index)
    if len(missing) and not zero_missing:
        raise ValueError("Unobserved months: " + ", ".join(map(str, missing))
                         + ". Use --zero-missing only when they are confirmed zero-sales months.")
    return grouped.reindex(index, fill_value=0).astype(float)


def estimate(name: str, values: np.ndarray) -> float:
    if name == "naive":
        return float(values[-1])
    if name == "mean_3":
        return float(np.mean(values[-3:]))
    if name == "trend":
        # Scale before regression, reducing risk of numerical overflow for large
        # revenues. Clip at zero because negative sales are outside this schema.
        scale = max(float(values.max()), 1.0)
        x = np.arange(len(values), dtype=float)
        slope, intercept = np.polyfit(x, values / scale, 1)
        return max(0.0, float((slope * len(values) + intercept) * scale))
    raise ValueError("Unknown forecasting model.")


def rolling_forecast(series: pd.Series, holdout: int = 3) -> tuple[pd.DataFrame, dict]:
    """Select by earlier rolling validation MAE; evaluate selected model on final months.

    Every prediction observes only the prefix of data ending before its target.
    Test actuals become available to predict the next month (one-step protocol).
    No future regression parameters or model selection use holdout data.
    """
    values = series.to_numpy(dtype=float)
    if holdout < 1 or len(values) < 6 + holdout:
        raise ValueError("Need at least six observed months plus the positive holdout length.")
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Monthly revenues must be finite and nonnegative.")
    methods = ["naive", "mean_3", "trend"]
    cutoff = len(values) - holdout
    records = []
    for t in range(3, len(values)):
        phase = "validation" if t < cutoff else "test"
        for model in methods:
            guess = estimate(model, values[:t])
            if not np.isfinite(guess):
                raise ValueError("Forecast overflow.")
            records.append({"month": str(series.index[t]), "phase": phase,
                            "model": model, "actual": float(values[t]), "prediction": guess,
                            "abs_error": abs(float(values[t]) - guess)})
    frame = pd.DataFrame(records)
    validation = frame[frame.phase.eq("validation")].groupby("model").abs_error.mean()
    chosen = min(methods, key=lambda method: (float(validation[method]), methods.index(method)))
    def scores(subset: pd.DataFrame) -> dict:
        errors = subset.abs_error.to_numpy()
        actual = subset.actual.to_numpy()
        scale = max(float(errors.max()), 1)
        denom = float(actual.sum())
        return {"n_months": len(errors), "mae": float(errors.mean()),
                "rmse": float(np.sqrt(np.mean((errors / scale) ** 2)) * scale),
                "wape_pct": None if denom == 0 else float(errors.sum() / denom * 100)}
    metrics = {
        "method": "rolling one-month ahead; pre-holdout validation selects model by MAE",
        "selected_model": chosen,
        "validation": {model: scores(frame[(frame.phase == "validation") & (frame.model == model)])
                       for model in methods},
        "test": {model: scores(frame[(frame.phase == "test") & (frame.model == model)])
                 for model in methods},
        "selected_test": scores(frame[(frame.phase == "test") & (frame.model == chosen)]),
        "next_month": str(series.index[-1] + 1),
        "next_prediction": estimate(chosen, values),
    }
    return frame, metrics


def robust_anomalies(df: pd.DataFrame, threshold: float = 3.5) -> pd.DataFrame:
    """Flag unusual transactions relative to category peers using median/MAD.

    Small groups (<10) are not evaluated. If MAD is zero, use IQR with a
    1.5× fence, or flag values different from the median if IQR is also zero.
    Full-sample exploratory flags, not a forecasting model or fraud classification.
    """
    out = []
    for category, group in df.groupby("Category", sort=True):
        if len(group) < 10:
            continue
        values = group.Sales.astype(float)
        median = float(values.median())
        mad = float((values - median).abs().median())
        if mad > 0:
            scores = 0.67448975 * (values - median).abs() / mad
            mask = scores > threshold
            method = "modified_z"
        else:
            q1, q3 = values.quantile([.25, .75])
            iqr = float(q3 - q1)
            if iqr > 0:
                mask = (values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)
                scores = (values - median).abs() / iqr
                method = "iqr_fence"
            else:
                mask = values.ne(median)
                scores = pd.Series(np.nan, index=values.index)
                method = "zero_dispersion"
        for row_id in group.index[mask]:
            row = group.loc[row_id]
            out.append({"source": int(row.source_number), "order_id": row.Order_ID,
                        "date": str(row.Order_Date.date()), "category": category,
                        "product": row.Product, "sales": float(row.Sales),
                        "category_median": median, "method": method, "score": scores.loc[row_id]})
    return pd.DataFrame(out, columns=["source", "order_id", "date", "category", "product",
                                    "sales", "category_median", "method", "score"])


def product_segments(df: pd.DataFrame) -> pd.DataFrame:
    """Segment products by cumulative revenue share; not customer segmentation."""
    frame = (df.groupby(["Category", "Product"], as_index=False)
             .agg(revenue=("Sales", "sum"), rows=("Sales", "size"))
             .sort_values(["revenue", "Category", "Product"], ascending=[False, True, True])
             .reset_index(drop=True))
    total = float(frame.revenue.sum())
    frame["share_pct"] = frame.revenue / total * 100 if total else 0.0
    frame["cumulative_share_pct"] = frame.share_pct.cumsum()
    before = frame.cumulative_share_pct - frame.share_pct
    frame["segment"] = np.where(before < 80, "A", np.where(before < 95, "B", "C")) if total else "Unclassified"
    return frame


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", nargs="+", type=Path,
                        default=[Path(__file__).parent / "data/synthetic_retail_sales.csv"])
    parser.add_argument("--out", required=True, type=Path, help="New or empty output directory")
    parser.add_argument("--overlap", choices=["error", "drop"], default="error")
    parser.add_argument("--zero-missing", action="store_true")
    parser.add_argument("--holdout", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
            raise ValueError("Output path must be a new or empty directory.")
        df, sources, dropped = combine_sources(args.input, args.overlap)
        series = monthly_sales(df, args.zero_missing)
        predictions, metrics = rolling_forecast(series, args.holdout)
        anomalies = robust_anomalies(df)
        segments = product_segments(df)
        args.out.mkdir(parents=True, exist_ok=True)
        series.rename("sales").rename_axis("month").to_csv(args.out / "monthly_sales.csv")
        predictions.to_csv(args.out / "forecast_backtest.csv", index=False)
        anomalies.to_csv(args.out / "anomaly_flags.csv", index=False)
        segments.to_csv(args.out / "product_segments.csv", index=False)
        report = {"sources": sources, "total_rows": len(df), "cross_source_overlap": dropped,
                  "zero_missing": args.zero_missing, "holdout_months": args.holdout,
                  "forecast": metrics, "flagged_rows": len(anomalies), "products": len(segments),
                  "limits": ["Monthly results assume supplied months are complete.",
                             "No 12-month seasonality can be validated with a single year.",
                             "Anomaly flags require human review; there are no fraud labels.",
                             "Segmentation is product-based; no customer IDs are present."]}
        report["files"] = {p.name: sha256(p) for p in sorted(args.out.glob("*.csv"))}
        (args.out / "intelligence_report.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"selected_model": metrics["selected_model"],
                          "test_mae": metrics["selected_test"]["mae"],
                          "test_wape_pct": metrics["selected_test"]["wape_pct"],
                          "rows": len(df), "flagged_rows": len(anomalies),
                          "products": len(segments)}, indent=2))
        return 0
    except (OSError, ValueError, ImportError, csv.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
