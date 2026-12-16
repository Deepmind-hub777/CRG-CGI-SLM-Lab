#!/usr/bin/env python3
"""
G2 File Integrity & G5 Baseline Lock Gate (CRG/CGI Hard Gate)
Checks:
  1. Non-empty file and EOF truncation markers
  2. Structural balance and syntax validity for .html/.htm, .json, .py, .md
  3. Optional SHA-256 baseline lock verification (--sha256-lock manifest.json, min prefix length 12)

Exit codes:
  0 - PASS
  2 - FAIL
  1 - ERROR
"""

import argparse
import ast
import hashlib
import json
import os
import re
import sys

MIN_LOCK_PREFIX = 12


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_file(path: str) -> dict:
    if not os.path.isfile(path):
        return {"target": path, "status": "FAIL", "issues": ["File not found"]}

    size = os.path.getsize(path)
    digest = sha256_file(path)
    ext = os.path.splitext(path)[1].lower()
    issues = []

    if size == 0:
        issues.append("File is empty (0 bytes)")
        return {"target": path, "bytes": size, "sha256": digest, "status": "FAIL", "issues": issues}

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    stripped = text.rstrip()
    if stripped.endswith("...") and ext in {".html", ".htm", ".json", ".py", ".js", ".ts"}:
        issues.append("Detected trailing '...' at EOF (suspected transfer truncation)")

    if ext in {".html", ".htm"}:
        lower = text.lower()
        if "<html" in lower and "</html>" not in lower:
            issues.append("Missing closing </html> tag")
        open_scripts = len(re.findall(r"<script\b[^>]*>", lower))
        close_scripts = len(re.findall(r"</script>", lower))
        if open_scripts != close_scripts:
            issues.append(f"Unbalanced <script> tags: open={open_scripts}, close={close_scripts}")
        open_styles = len(re.findall(r"<style\b[^>]*>", lower))
        close_styles = len(re.findall(r"</style>", lower))
        if open_styles != close_styles:
            issues.append(f"Unbalanced <style> tags: open={open_styles}, close={close_styles}")

    elif ext == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            issues.append(f"Invalid JSON: {e.msg} at line {e.lineno}, col {e.colno}")

    elif ext == ".py":
        try:
            ast.parse(text, filename=path)
        except SyntaxError as e:
            issues.append(f"Python AST SyntaxError: {e.msg} at line {e.lineno}, col {e.offset}")

    elif ext == ".md":
        fence_count = len(re.findall(r"^```", text, flags=re.MULTILINE))
        if fence_count % 2 != 0:
            issues.append(f"Unclosed Markdown code fence count={fence_count}")

    return {
        "target": path,
        "bytes": size,
        "sha256": digest,
        "status": "FAIL" if issues else "PASS",
        "issues": issues,
    }


def check_lock(manifest_path: str) -> tuple:
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    diffs = []
    for rel_path, expected_hash in manifest.items():
        if not isinstance(expected_hash, str) or len(expected_hash.strip()) < MIN_LOCK_PREFIX:
            raise ValueError(f"Lock prefix for {rel_path} is shorter than {MIN_LOCK_PREFIX} hex chars")
        if not os.path.isfile(rel_path):
            diffs.append({"file": rel_path, "reason": "MISSING", "expected": expected_hash, "actual": None})
            continue
        actual_hash = sha256_file(rel_path)
        if not actual_hash.startswith(expected_hash.lower()):
            diffs.append({"file": rel_path, "reason": "HASH_MISMATCH", "expected": expected_hash, "actual": actual_hash})
    return {
        "gate": "G5_BASELINE_LOCK",
        "manifest": manifest_path,
        "status": "FAIL" if diffs else "PASS",
        "diffs": diffs,
    }, bool(diffs)


def main() -> int:
    parser = argparse.ArgumentParser(description="CRG/CGI File Integrity & G5 Baseline Lock Gate")
    parser.add_argument("files", nargs="*", help="Files to check")
    parser.add_argument("--sha256-lock", dest="lock_file", help="JSON mapping {filepath: sha256_prefix}")
    args = parser.parse_args()

    if not args.files and not args.lock_file:
        parser.print_help(sys.stderr)
        return 1

    report = {"gate": "INTEGRITY_GATE", "files": [], "baseline_lock": None}
    failed = False

    for fp in args.files:
        res = check_file(fp)
        report["files"].append(res)
        if res["status"] != "PASS":
            failed = True

    if args.lock_file:
        try:
            lock_res, lock_failed = check_lock(args.lock_file)
            report["baseline_lock"] = lock_res
            if lock_failed:
                failed = True
        except Exception as exc:
            print(json.dumps({"gate": "G5_BASELINE_LOCK", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
            return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
