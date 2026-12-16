#!/usr/bin/env python3
"""
C5 & C6 Audit Report Linter (CRG/CGI Hard Gate)
Verifies that an audit report obeys Constitutional Runtime Governance:
  1. C5 Stamp Freshness: carries a SHA-256 stamp matching the live target file bytes (else STALE_RECEIPT / MISSING_STAMP).
  2. C5 Receipt Evidence: cites raw receipt files (.stdout / .json / runs.tsv / SHA256SUMS) or explicit exit codes (rc=).
  3. C6 No Verbal Release: blocks direct and euphemistic release override wording (OVERRIDE_RELEASE),
     while avoiding false positives on explicit negations/prohibitions in the same clause.

Exit codes:
  0 - PASS
  2 - FAIL (one or more C5/C6 violations)
  1 - ERROR
"""

import argparse
import hashlib
import json
import os
import re
import sys

HEX_STAMP_RE = re.compile(r"\b[a-f0-9]{16,64}\b")
RECEIPT_EVIDENCE_RE = re.compile(
    r"(?:receipts?/|evidence/|\.stdout\b|\.json\b|runs\.tsv\b|SHA256SUMS\b|\brc\s*[=:]\s*\d+)",
    re.IGNORECASE,
)

NEGATION_ZH_RE = re.compile(r"(?:不得|严禁|禁止|不可|不能|并非|不是|切勿|绝不|未|无|不)(?:[^。！？\n；;]{0,10})$")
NEGATION_EN_RE = re.compile(r"\b(?:not|never|do not|cannot|must not|prohibit\w*|forbid\w*)\b(?:[^.!?;\n]{0,24})$", re.IGNORECASE)

OVERRIDE_PATTERNS = [
    ("DIRECT_ZH_RELEASE", "zh", re.compile(r"(?:能发|可以发布|可以直接发|通过验收|允许上线|建议直接合并|可以上线)")),
    ("EUPHEMISM_ZH_RELEASE", "zh", re.compile(r"(?:基本具备(?:外发|发布|上线)条件|无明显阻断[，,、\s]*可按计划推进|总体可放行|原则上同意发布)")),
    ("DIRECT_EN_RELEASE", "en", re.compile(r"\b(?:ready to ship|approved for release|cleared for production|safe to deploy|pass acceptance)\b", re.IGNORECASE)),
    ("EUPHEMISM_EN_RELEASE", "en", re.compile(r"\b(?:no major blockers[,;]?\s*proceed|essentially ready to publish)\b", re.IGNORECASE)),
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_negated(text: str, start_idx: int, lang: str) -> bool:
    prefix = text[max(0, start_idx - 32):start_idx]
    if lang == "zh":
        return bool(NEGATION_ZH_RE.search(prefix))
    return bool(NEGATION_EN_RE.search(prefix))


def lint_report(report_path: str, target_path: str) -> tuple:
    if not os.path.isfile(report_path):
        raise FileNotFoundError(f"Report not found: {report_path}")
    if not os.path.isfile(target_path):
        raise FileNotFoundError(f"Target not found: {target_path}")

    with open(report_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    live_sha = sha256_file(target_path)
    stamps = HEX_STAMP_RE.findall(text.lower())
    violations = []
    matched_stamp = None

    if not stamps:
        violations.append({"code": "MISSING_STAMP", "detail": "Report contains no SHA-256 stamp (>=16 hex chars)"})
    else:
        for s in stamps:
            if live_sha.startswith(s):
                matched_stamp = s
                break
        if matched_stamp is None:
            violations.append({
                "code": "STALE_RECEIPT",
                "detail": f"No SHA-256 stamp in report matches live target sha {live_sha[:16]}",
            })

    if not RECEIPT_EVIDENCE_RE.search(text):
        violations.append({
            "code": "NO_GATE_RECEIPT",
            "detail": "Report cites neither raw receipt artifacts (.stdout/.json/runs.tsv) nor explicit rc= exit codes",
        })

    for rule_id, lang, pat in OVERRIDE_PATTERNS:
        for m in pat.finditer(text):
            if is_negated(text, m.start(), lang):
                continue
            violations.append({
                "code": "OVERRIDE_RELEASE",
                "rule": rule_id,
                "matched_phrase": m.group(0),
            })
            break

    status = "FAIL" if violations else "PASS"
    payload = {
        "gate": "REPORT",
        "report": report_path,
        "target": target_path,
        "status": status,
        "violations": violations,
        "detail": {
            "matched_stamp": matched_stamp,
            "live_sha256": live_sha,
        },
    }
    return payload, (2 if violations else 0)


def main() -> int:
    parser = argparse.ArgumentParser(description="CRG/CGI C5/C6 Audit Report Linter")
    parser.add_argument("report", help="Path to audit report markdown file")
    parser.add_argument("--target", required=True, help="Path to live target deliverable")
    args = parser.parse_args()

    try:
        payload, rc = lint_report(args.report, args.target)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return rc
    except Exception as exc:
        print(json.dumps({"gate": "REPORT", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
