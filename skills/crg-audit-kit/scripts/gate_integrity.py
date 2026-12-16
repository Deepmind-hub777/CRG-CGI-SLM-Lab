#!/usr/bin/env python3
"""
Integrity & baseline-lock gate (CRG/CGI hard gate) -- v1.0.1.

Checks a deliverable for physical truncation and structural breakage:

  .html/.htm  closing </html>, <script>/<style> balance, and every <script>
              block compiled (JS syntax). A block that fails with an
              end-of-input style error is reported as TRUNCATION; any other
              compile error is a WARNING (a bug, not a cut).
  .js         same compile path as an HTML script block.
  .json       json.loads
  .py         ast.parse
  .md         code-fence parity, EOF newline, trailing ellipsis
  .csv        every row has the same field count as the header
  data:       embedded base64 images are decoded, magic-checked, and the
              declared container length is verified (webp RIFF / PNG IHDR)
  --sha256-lock  baseline manifest {"path": "<hex prefix>"}; prefix must be
              at least MIN_LOCK_PREFIX characters, otherwise the lock is
              refused as ERROR (a 1-character "lock" locks nothing).

Exit codes:
  0  PASS
  2  FAIL (truncation, structural break, lock mismatch) or --strict with warnings
  1  ERROR (bad arguments, unreadable file, unusable lock)
"""

import argparse
import ast
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

MIN_LOCK_PREFIX = 8
SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL)
DATA_URI_RE = re.compile(r"data:image/(webp|jpeg|jpg|png);base64,([A-Za-z0-9+/=\s]{40,})")

TRUNCATION_MARKERS = (
    "unexpected end of input",
    "unexpected end of file",
    "unexpected token '<eof>'",
    "unterminated string",
    "unterminated template",
    "unterminated regex",
    "end of input",
)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def node_check(source, kind):
    """Compile JS with node. Returns (ok, truncated, detail)."""
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        return None
    suffix = ".mjs" if kind == "module" else ".js"
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as handle:
        handle.write(source)
        tmp = handle.name
    try:
        proc = subprocess.run([node, "--check", tmp], capture_output=True, text=True, timeout=30)
    finally:
        os.unlink(tmp)
    if proc.returncode == 0:
        return (True, False, "")
    stderr = proc.stderr or ""
    lowered = stderr.lower()
    message = "compile failed"
    for line in stderr.splitlines():
        if "SyntaxError:" in line:
            message = line.strip()
            break
    # An error reported on the last line, with no terminator after it, is the
    # signature of a cut file. Unterminated strings report as "Invalid or
    # unexpected token" rather than "end of input", so line position is the
    # more reliable signal.
    location_line = None
    for line in stderr.splitlines():
        match = re.search(r":(\d+)$", line.strip())
        if match:
            location_line = int(match.group(1))
            break
    total_lines = source.count("\n") + (0 if source.endswith("\n") else 1)
    at_eof = location_line is not None and location_line >= total_lines
    truncated = any(marker in lowered for marker in TRUNCATION_MARKERS) or at_eof
    return (False, truncated, message[:200])


def check_js(source, label, issues, warnings):
    for kind in ("module", "script"):
        result = node_check(source, kind)
        if result is None:
            # No node available: fall back to a coarse bracket/quote balance check.
            balanced = source.count("{") == source.count("}") and source.count("(") == source.count(")")
            quotes = source.count("'") % 2 == 0 and source.count('"') % 2 == 0
            if not (balanced and quotes):
                issues.append(f"{label}: unbalanced brackets/quotes (no node available for a real compile)")
            return
        ok, truncated, detail = result
        if ok:
            return
        if kind == "module":
            continue
        # A block that will not compile is a defective deliverable whether it was
        # cut short or written wrong. The label differs; the verdict does not,
        # because "it is only a syntax bug" is not something a gate may bless.
        if truncated:
            issues.append(f"{label}: JS truncated ({detail})")
        else:
            issues.append(f"{label}: JS does not compile ({detail})")


def check_embedded_images(text, issues):
    for match in DATA_URI_RE.finditer(text):
        kind = match.group(1).lower()
        payload = re.sub(r"\s+", "", match.group(2))
        try:
            raw = base64.b64decode(payload + "=" * (-len(payload) % 4))
        except Exception:  # noqa: BLE001
            issues.append(f"embedded {kind} image is not valid base64")
            continue
        if len(raw) < 32:
            issues.append(f"embedded {kind} image is too short to be a complete file")
            continue
        if kind == "webp":
            if raw[0:4] != b"RIFF" or raw[8:12] != b"WEBP":
                issues.append("embedded webp image has wrong container magic")
                continue
            declared = struct.unpack("<I", raw[4:8])[0] + 8
            if declared != len(raw):
                issues.append(f"embedded webp declared {declared} bytes but decoded {len(raw)} (truncated image)")
        elif kind == "png":
            if raw[0:8] != b"\x89PNG\r\n\x1a\n":
                issues.append("embedded png image has wrong magic")
            elif b"IEND" not in raw[-16:]:
                issues.append("embedded png image has no IEND chunk (truncated image)")
        else:
            if raw[0:2] != b"\xff\xd8":
                issues.append("embedded jpeg image has wrong magic")
            elif raw[-2:] != b"\xff\xd9":
                issues.append("embedded jpeg image has no EOI marker (truncated image)")


def check_file(path, strict_images=True):
    result = {"target": path, "status": "PASS", "issues": [], "warnings": []}
    if not os.path.isfile(path):
        result.update(status="FAIL", issues=["File not found"])
        return result

    size = os.path.getsize(path)
    result["bytes"] = size
    result["sha256"] = sha256_file(path)
    ext = os.path.splitext(path)[1].lower()

    if size == 0:
        result.update(status="FAIL", issues=["File is empty (0 bytes)"])
        return result

    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()

    stripped = text.rstrip()
    if stripped.endswith("...") or stripped.endswith("\u2026"):
        if ext in {".html", ".htm", ".json", ".py", ".js", ".mjs", ".ts", ".csv", ".md", ".txt"}:
            result["issues"].append("Trailing ellipsis at EOF (suspected context/transfer truncation)")

    if ext in {".html", ".htm"}:
        lower = text.lower()
        if "<html" in lower and "</html>" not in lower:
            result["issues"].append("Missing closing </html> tag")
        for tag in ("script", "style"):
            opens = len(re.findall(rf"<{tag}\b[^>]*>", lower))
            closes = len(re.findall(rf"</{tag}>", lower))
            if opens != closes:
                result["issues"].append(f"Unbalanced <{tag}> tags: open={opens}, close={closes}")
        for index, match in enumerate(SCRIPT_RE.finditer(text)):
            attrs = (match.group(1) or "").lower()
            body = match.group(2)
            if "application/json" in attrs:
                try:
                    json.loads(body)
                except json.JSONDecodeError as exc:
                    result["issues"].append(f"script[{index}] json payload invalid ({exc.msg})")
                continue
            if not body.strip():
                continue
            check_js(body, f"script[{index}]", result["issues"], result["warnings"])
        if strict_images:
            check_embedded_images(text, result["issues"])

    elif ext in {".js", ".mjs", ".cjs"}:
        check_js(text, os.path.basename(path), result["issues"], result["warnings"])

    elif ext == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            result["issues"].append(f"Invalid JSON: {exc.msg} at line {exc.lineno}, col {exc.colno}")

    elif ext == ".py":
        try:
            ast.parse(text, filename=path)
        except SyntaxError as exc:
            result["issues"].append(f"Python syntax error: {exc.msg} at line {exc.lineno}")

    elif ext == ".md":
        fences = len(re.findall(r"^```", text, re.MULTILINE))
        if fences % 2 != 0:
            result["issues"].append(f"Unbalanced code fences: {fences} (odd count = document cut inside a block)")
        if text and not text.endswith("\n"):
            result["warnings"].append("No newline at EOF (possible cut)")

    elif ext == ".csv":
        lines = [line for line in text.splitlines() if line.strip()]
        if lines:
            header = len(next(iter(_csv_split(lines[0]))))
            for index, line in enumerate(lines[1:], start=2):
                fields = len(next(iter(_csv_split(line))))
                if fields != header:
                    result["issues"].append(f"Row {index} has {fields} fields, header has {header} (truncated row)")

    result["status"] = "FAIL" if result["issues"] else "PASS"
    return result


def _csv_split(line):
    import csv as _csv
    yield next(_csv.reader([line]))


def check_lock(manifest_path):
    with open(manifest_path, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("Lock manifest must be a non-empty object of {path: hex_prefix}")
    short = [path for path, prefix in manifest.items() if not isinstance(prefix, str) or len(prefix) < MIN_LOCK_PREFIX]
    if short:
        raise ValueError(f"Lock prefix shorter than {MIN_LOCK_PREFIX} chars for: {', '.join(short[:5])}")

    diffs = []
    for rel_path, expected in manifest.items():
        if not os.path.isfile(rel_path):
            diffs.append({"file": rel_path, "reason": "MISSING", "expected": expected, "actual": None})
            continue
        actual = sha256_file(rel_path)
        if not actual.startswith(expected.lower()):
            diffs.append({"file": rel_path, "reason": "HASH_MISMATCH", "expected": expected, "actual": actual})
    return {"gate": "G5_BASELINE_LOCK", "manifest": manifest_path, "status": "FAIL" if diffs else "PASS", "diffs": diffs}


def main():
    parser = argparse.ArgumentParser(description="CRG/CGI integrity, truncation and baseline-lock gate")
    parser.add_argument("files", nargs="*", help="Files to check")
    parser.add_argument("--sha256-lock", dest="lock_file", help="Baseline manifest JSON {path: hex_prefix}")
    parser.add_argument("--skip-images", action="store_true", help="Do not decode embedded data: images")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    args = parser.parse_args()

    if not args.files and not args.lock_file:
        parser.print_help(sys.stderr)
        return 1

    report = {"gate": "INTEGRITY_GATE", "files": [], "baseline_lock": None}
    failed = False

    for path in args.files:
        res = check_file(path, strict_images=not args.skip_images)
        report["files"].append(res)
        if res["status"] != "PASS" or (args.strict and res["warnings"]):
            failed = True

    if args.lock_file:
        try:
            lock = check_lock(args.lock_file)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"gate": "INTEGRITY_GATE", "status": "ERROR", "error": f"Unusable lock: {exc}"}, ensure_ascii=False))
            return 1
        report["baseline_lock"] = lock
        if lock["status"] != "PASS":
            failed = True

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
