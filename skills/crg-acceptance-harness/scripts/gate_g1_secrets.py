#!/usr/bin/env python3
"""
G1 Credential Gate (CRG/CGI Hard Gate)
Scans plain text files and Office XML archives (.docx/.xlsx/.pptx) for hardcoded credentials.
Strict G1 Redaction: On hit, outputs BLOCKED_CREDENTIAL, admitted_events=0, and <REDACTED>.
NEVER echoes matched substrings and NEVER prints secret lengths.

Exit codes:
  0 - PASS
  2 - BLOCKED_CREDENTIAL
  1 - ERROR
"""

import json
import os
import re
import sys
import zipfile

PATTERNS = [
    ("GITHUB_CLASSIC_PAT", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("GITHUB_FINE_GRAINED_PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("GITHUB_SERVER_TOKEN", re.compile(r"ghs_[A-Za-z0-9]{20,}")),
    ("OPENAI_OR_API_SK", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("AWS_ACCESS_KEY_ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

OFFICE_EXTS = {".docx", ".xlsx", ".pptx"}
OFFICE_XML_RE = re.compile(r"^(word|xl|ppt)/.*\.xml$", re.IGNORECASE)
TAG_STRIP_RE = re.compile(r"<[^>]+>")


def scan_text(text: str, location: str) -> list:
    hits = []
    candidates = [text]
    if "<" in text and ">" in text:
        candidates.append(TAG_STRIP_RE.sub("", text))

    seen_rules = set()
    for candidate in candidates:
        for rule_name, pattern in PATTERNS:
            if rule_name in seen_rules:
                continue
            if pattern.search(candidate):
                seen_rules.add(rule_name)
                hits.append({
                    "rule": rule_name,
                    "location": location,
                    "match": "<REDACTED>",
                })
    return hits


def scan_file(path: str) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = os.path.splitext(path)[1].lower()
    hits = []

    if ext in OFFICE_EXTS:
        with zipfile.ZipFile(path, "r") as zf:
            for member in zf.namelist():
                if OFFICE_XML_RE.match(member):
                    raw = zf.read(member).decode("utf-8", errors="ignore")
                    hits.extend(scan_text(raw, f"{path}::{member}"))
    else:
        with open(path, "rb") as f:
            raw = f.read().decode("utf-8", errors="ignore")
        hits.extend(scan_text(raw, path))

    if hits:
        return {
            "gate": "G1_CREDENTIAL",
            "target": path,
            "status": "BLOCKED_CREDENTIAL",
            "admitted_events": 0,
            "hits": hits,
        }
    return {
        "gate": "G1_CREDENTIAL",
        "target": path,
        "status": "PASS",
        "hits": [],
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 gate_g1_secrets.py <file1> [file2 ...]", file=sys.stderr)
        return 1

    overall_blocked = False
    results = []
    for target in sys.argv[1:]:
        try:
            res = scan_file(target)
            results.append(res)
            if res["status"] == "BLOCKED_CREDENTIAL":
                overall_blocked = True
        except Exception as exc:
            print(json.dumps({"gate": "G1_CREDENTIAL", "target": target, "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
            return 1

    print(json.dumps({"gate": "G1_CREDENTIAL", "results": results}, ensure_ascii=False, indent=2))
    return 2 if overall_blocked else 0


if __name__ == "__main__":
    sys.exit(main())
