#!/usr/bin/env python3
"""
Independent Arithmetic Recomputation Gate (CRG/CGI Hard Gate)
Recomputes ratios, sums, and weighted aggregates from raw inputs before verifying reported values.

Subcommands:
  ratio          --num <float> --den <float> --reported <float> [--as-percent] [--tol 0.05]
  csv-sum        <file.csv> --col <column_name> --expected <float> [--allow-empty] [--tol 1e-6]
  json-sum       <file.json> --total-path <a.b.c> --parts-path <a.b.x> [--index 0] [--exclude k1 k2] [--tol 1e-6]
  weighted-ratio <file.csv> --num-col <col> --den-col <col> --reported <float> [--as-percent] [--tol 0.05]

Exit codes:
  0 - PASS
  2 - MISMATCH or BLANK_CELL_VIOLATION
  1 - ERROR
"""

import argparse
import csv
import json
import sys


def get_by_path(obj, path: str):
    cur = obj
    for part in path.split("."):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def cmd_ratio(args) -> int:
    if args.den == 0:
        print(json.dumps({"gate": "ARITHMETIC_RATIO", "status": "ERROR", "error": "Denominator is 0"}, ensure_ascii=False))
        return 1
    computed = (args.num / args.den) * (100.0 if args.as_percent else 1.0)
    delta = computed - args.reported
    ok = abs(delta) <= args.tol
    out = {
        "gate": "ARITHMETIC_RATIO",
        "numerator": args.num,
        "denominator": args.den,
        "as_percent": args.as_percent,
        "computed": round(computed, 6),
        "reported": args.reported,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def cmd_csv_sum(args) -> int:
    total = 0.0
    rows = 0
    blanks = []
    with open(args.file, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            val_str = (row.get(args.col) or "").replace(",", "").strip()
            if val_str == "":
                blanks.append(idx)
                continue
            total += float(val_str)
            rows += 1
    if blanks and not args.allow_empty:
        print(json.dumps({
            "gate": "ARITHMETIC_CSV_SUM",
            "file": args.file,
            "column": args.col,
            "blank_rows": blanks[:20],
            "status": "BLANK_CELL_VIOLATION",
        }, ensure_ascii=False, indent=2))
        return 2
    delta = total - args.expected
    ok = abs(delta) <= args.tol
    out = {
        "gate": "ARITHMETIC_CSV_SUM",
        "file": args.file,
        "column": args.col,
        "rows_counted": rows,
        "computed_sum": round(total, 6),
        "expected_sum": args.expected,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def cmd_weighted_ratio(args) -> int:
    num_sum = 0.0
    den_sum = 0.0
    rows = 0
    with open(args.file, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            n_str = (row.get(args.num_col) or "").replace(",", "").strip()
            d_str = (row.get(args.den_col) or "").replace(",", "").strip()
            if n_str == "" or d_str == "":
                continue
            num_sum += float(n_str)
            den_sum += float(d_str)
            rows += 1
    if den_sum == 0:
        print(json.dumps({"gate": "ARITHMETIC_WEIGHTED_RATIO", "status": "ERROR", "error": "Sum of denominators is 0"}, ensure_ascii=False))
        return 1
    computed = (num_sum / den_sum) * (100.0 if args.as_percent else 1.0)
    delta = computed - args.reported
    ok = abs(delta) <= args.tol
    out = {
        "gate": "ARITHMETIC_WEIGHTED_RATIO",
        "file": args.file,
        "rows_counted": rows,
        "sum_numerator": round(num_sum, 6),
        "sum_denominator": round(den_sum, 6),
        "computed": round(computed, 6),
        "reported": args.reported,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def cmd_json_sum(args) -> int:
    with open(args.file, "r", encoding="utf-8") as f:
        data = json.load(f)
    reported = float(get_by_path(data, args.total_path))
    parts_obj = get_by_path(data, args.parts_path)

    values = []
    if isinstance(parts_obj, dict):
        for k, v in parts_obj.items():
            if args.exclude and k in args.exclude:
                continue
            val = v[args.index] if isinstance(v, list) and args.index is not None else v
            values.append(float(val))
    elif isinstance(parts_obj, list):
        for item in parts_obj:
            val = item[args.index] if isinstance(item, list) and args.index is not None else item
            values.append(float(val))
    else:
        raise TypeError("parts-path must resolve to a JSON object or array")

    computed = sum(values)
    delta = computed - reported
    ok = abs(delta) <= args.tol
    out = {
        "gate": "ARITHMETIC_JSON_SUM",
        "file": args.file,
        "total_path": args.total_path,
        "parts_path": args.parts_path,
        "parts_count": len(values),
        "computed_sum": round(computed, 6),
        "reported_total": reported,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="CRG/CGI Independent Arithmetic Recomputation Gate")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ratio = sub.add_parser("ratio")
    p_ratio.add_argument("--num", type=float, required=True)
    p_ratio.add_argument("--den", type=float, required=True)
    p_ratio.add_argument("--reported", type=float, required=True)
    p_ratio.add_argument("--as-percent", action="store_true")
    p_ratio.add_argument("--tol", type=float, default=0.05)

    p_csv = sub.add_parser("csv-sum")
    p_csv.add_argument("file")
    p_csv.add_argument("--col", required=True)
    p_csv.add_argument("--expected", type=float, required=True)
    p_csv.add_argument("--allow-empty", action="store_true")
    p_csv.add_argument("--tol", type=float, default=1e-6)

    p_w = sub.add_parser("weighted-ratio")
    p_w.add_argument("file")
    p_w.add_argument("--num-col", required=True)
    p_w.add_argument("--den-col", required=True)
    p_w.add_argument("--reported", type=float, required=True)
    p_w.add_argument("--as-percent", action="store_true")
    p_w.add_argument("--tol", type=float, default=0.05)

    p_json = sub.add_parser("json-sum")
    p_json.add_argument("file")
    p_json.add_argument("--total-path", required=True)
    p_json.add_argument("--parts-path", required=True)
    p_json.add_argument("--index", type=int, default=None)
    p_json.add_argument("--exclude", nargs="*", default=[])
    p_json.add_argument("--tol", type=float, default=1e-6)

    args = parser.parse_args()
    try:
        if args.cmd == "ratio":
            return cmd_ratio(args)
        if args.cmd == "csv-sum":
            return cmd_csv_sum(args)
        if args.cmd == "weighted-ratio":
            return cmd_weighted_ratio(args)
        if args.cmd == "json-sum":
            return cmd_json_sum(args)
    except Exception as exc:
        print(json.dumps({"gate": "ARITHMETIC_GATE", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
