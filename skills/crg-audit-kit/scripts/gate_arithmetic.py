#!/usr/bin/env python3
"""
Independent arithmetic recomputation gate (CRG/CGI hard gate) -- v1.0.1.

Recomputes a reported number from raw inputs before believing it.

Subcommands
  ratio        --num N --den D --reported R [--as-percent] [--tol T]
  csv-sum      <file.csv> --col C --expected E [--tol T] [--allow-empty]
  json-sum     <file.json> --total-path A.B --parts-path A.C [--index i]
               [--exclude k1 k2] [--tol T]
  agg          <file.csv> --num-col N --den-col D --expected E [--as-percent]
               [--tol T]        # weighted aggregate: sum(N) / sum(D)

Notes
  * csv-sum never silently drops rows. Blank cells are counted and reported as
    rows_skipped; a non-zero skip count fails the gate unless --allow-empty.
  * ratio compares against a tolerance expressed in the same unit as the
    reported value. Default 0.05 (percentage points when --as-percent). If the
    reported value has 2 decimals, pass --tol 0.005 -- a 0.05 tolerance would
    let a wrong second decimal through.

Exit codes
  0 PASS / 2 MISMATCH / 1 ERROR
"""

import argparse
import csv
import json
import sys


def get_by_path(obj, path):
    cur = obj
    for part in path.split("."):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def _emit(payload, ok):
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def cmd_ratio(args):
    if args.den == 0:
        print(json.dumps({"gate": "ARITHMETIC_RATIO", "status": "ERROR", "error": "Denominator is 0"}, ensure_ascii=False))
        return 1
    computed = args.num / args.den * (100.0 if args.as_percent else 1.0)
    delta = computed - args.reported
    ok = abs(delta) <= args.tol
    return _emit({
        "gate": "ARITHMETIC_RATIO",
        "numerator": args.num,
        "denominator": args.den,
        "as_percent": args.as_percent,
        "computed": round(computed, 6),
        "reported": args.reported,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }, ok)


def _read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def cmd_csv_sum(args):
    rows = _read_csv(args.file)
    total, counted, skipped = 0.0, 0, 0
    for row in rows:
        value = (row.get(args.col) or "").replace(",", "").strip()
        if value == "":
            skipped += 1
            continue
        total += float(value)
        counted += 1
    delta = total - args.expected
    ok = abs(delta) <= args.tol and (skipped == 0 or args.allow_empty)
    payload = {
        "gate": "ARITHMETIC_CSV_SUM",
        "file": args.file,
        "column": args.col,
        "rows_total": len(rows),
        "rows_counted": counted,
        "rows_skipped": skipped,
        "computed_sum": round(total, 6),
        "expected_sum": args.expected,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }
    if skipped:
        payload["note"] = "Blank cells were skipped; the sum covers fewer rows than the file holds."
    return _emit(payload, ok)


def cmd_json_sum(args):
    with open(args.file, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    reported = float(get_by_path(data, args.total_path))
    parts = get_by_path(data, args.parts_path)

    values = []
    if isinstance(parts, dict):
        for key, val in parts.items():
            if key in args.exclude:
                continue
            values.append(float(val[args.index]) if isinstance(val, list) and args.index is not None else float(val))
    elif isinstance(parts, list):
        for item in parts:
            values.append(float(item[args.index]) if isinstance(item, list) and args.index is not None else float(item))
    else:
        raise TypeError("parts-path must resolve to an object or array; use --index when each part is a list")

    computed = sum(values)
    delta = computed - reported
    ok = abs(delta) <= args.tol
    return _emit({
        "gate": "ARITHMETIC_JSON_SUM",
        "file": args.file,
        "total_path": args.total_path,
        "parts_path": args.parts_path,
        "parts_count": len(values),
        "computed_sum": round(computed, 6),
        "reported_total": reported,
        "delta": round(delta, 6),
        "status": "PASS" if ok else "MISMATCH",
    }, ok)


def cmd_agg(args):
    rows = _read_csv(args.file)
    num = den = 0.0
    counted = 0
    for row in rows:
        n = (row.get(args.num_col) or "").replace(",", "").strip()
        d = (row.get(args.den_col) or "").replace(",", "").strip()
        if n == "" or d == "":
            continue
        num += float(n)
        den += float(d)
        counted += 1
    if den == 0:
        print(json.dumps({"gate": "ARITHMETIC_AGG", "status": "ERROR", "error": "Summed denominator is 0"}, ensure_ascii=False))
        return 1
    computed = num / den * (100.0 if args.as_percent else 1.0)
    delta = computed - args.expected
    ok = abs(delta) <= args.tol
    return _emit({
        "gate": "ARITHMETIC_AGG",
        "file": args.file,
        "num_col": args.num_col,
        "den_col": args.den_col,
        "rows_used": counted,
        "rows_total": len(rows),
        "sum_numerator": round(num, 6),
        "sum_denominator": round(den, 6),
        "as_percent": args.as_percent,
        "computed": round(computed, 6),
        "expected": args.expected,
        "delta": round(delta, 6),
        "tolerance": args.tol,
        "status": "PASS" if ok else "MISMATCH",
    }, ok)


def main():
    parser = argparse.ArgumentParser(description="CRG/CGI independent arithmetic recomputation gate")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ratio = sub.add_parser("ratio", help="Recompute a ratio or percentage from numerator and denominator")
    p_ratio.add_argument("--num", type=float, required=True)
    p_ratio.add_argument("--den", type=float, required=True)
    p_ratio.add_argument("--reported", type=float, required=True)
    p_ratio.add_argument("--as-percent", action="store_true")
    p_ratio.add_argument("--tol", type=float, default=0.05)

    p_csv = sub.add_parser("csv-sum", help="Recompute a column sum")
    p_csv.add_argument("file")
    p_csv.add_argument("--col", required=True)
    p_csv.add_argument("--expected", type=float, required=True)
    p_csv.add_argument("--tol", type=float, default=1e-6)
    p_csv.add_argument("--allow-empty", action="store_true", help="Do not fail on skipped blank cells")

    p_json = sub.add_parser("json-sum", help="Reconcile a JSON total against its components")
    p_json.add_argument("file")
    p_json.add_argument("--total-path", required=True)
    p_json.add_argument("--parts-path", required=True)
    p_json.add_argument("--index", type=int, default=None)
    p_json.add_argument("--exclude", nargs="*", default=[])
    p_json.add_argument("--tol", type=float, default=1e-6)

    p_agg = sub.add_parser("agg", help="Weighted aggregate from two CSV columns: sum(num)/sum(den)")
    p_agg.add_argument("file")
    p_agg.add_argument("--num-col", required=True)
    p_agg.add_argument("--den-col", required=True)
    p_agg.add_argument("--expected", type=float, required=True)
    p_agg.add_argument("--as-percent", action="store_true")
    p_agg.add_argument("--tol", type=float, default=0.05)

    args = parser.parse_args()
    try:
        if args.cmd == "ratio":
            return cmd_ratio(args)
        if args.cmd == "csv-sum":
            return cmd_csv_sum(args)
        if args.cmd == "json-sum":
            return cmd_json_sum(args)
        if args.cmd == "agg":
            return cmd_agg(args)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"gate": "ARITHMETIC_GATE", "status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
