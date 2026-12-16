#!/usr/bin/env python3
"""
Stage-Aware Compliance Gate (CRG/CGI Hard Gate)
Detects unresolved pending compliance markers in BOTH quoted JSON keys ("terms": "pending")
and unquoted JS/YAML keys (terms: "pending" / reuse: "... pending ...").

Behavior by stage:
  --stage dev     : warns on pending markers (exit code 0)
  --stage release : blocks on pending markers (exit code 2)

Exit codes:
  0 - PASS or WARN (dev stage)
  2 - BLOCKED (release stage pending compliance found)
  1 - ERROR
"""

import argparse
import hashlib
import json
import os
import re
import sys

FIELD_RE = re.compile(
    r"""(?:["'](?P<qkey>terms|reuse|license|redistribution)["']|\b(?P<ukey>terms|reuse|license|redistribution)\b)\s*:\s*(?P<quote>["'])(?P<val>[^"'\r\n]{1,300})(?P=quote)""",
    re.IGNORECASE,
)

PENDING_TOKEN_RE = re.compile(r"\b(pending|tbd|unverified|todo)\b", re.IGNORECASE)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_compliance(path: str, stage: str) -> tuple:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    total_fields = 0
    pending_hits = []
    by_key = {}

    for lineno, line in enumerate(lines, start=1):
        for m in FIELD_RE.finditer(line):
            key = (m.group("qkey") or m.group("ukey")).lower()
            val = m.group("val").strip()
            total_fields += 1
            if PENDING_TOKEN_RE.search(val):
                by_key[key] = by_key.get(key, 0) + 1
                if len(pending_hits) < 25:
                    pending_hits.append({"line": lineno, "key": key, "value": val})

    pending_total = sum(by_key.values())
    if pending_total == 0:
        status = "PASS"
        rc = 0
    elif stage == "dev":
        status = "WARN"
        rc = 0
    else:
        status = "BLOCKED_COMPLIANCE_PENDING"
        rc = 2

    payload = {
        "gate": "COMPLIANCE_PENDING",
        "stage": stage,
        "target": path,
        "sha256": sha256_file(path),
        "total_compliance_fields": total_fields,
        "pending_count": pending_total,
        "pending_by_key": by_key,
        "sample_hits": pending_hits,
        "status": status,
        "note": "pass means no pending marker detected; legal release authority stays with the human",
    }
    return payload, rc


def main() -> int:
    parser = argparse.ArgumentParser(description="CRG/CGI Stage-Aware Compliance Gate")
    parser.add_argument("target", help="Target file to scan")
    parser.add_argument("--stage", choices=["dev", "release"], default="release")
    args = parser.parse_args()

    try:
        payload, rc = scan_compliance(args.target, args.stage)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return rc
    except Exception as exc:
        print(json.dumps({"gate": "COMPLIANCE_PENDING", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
