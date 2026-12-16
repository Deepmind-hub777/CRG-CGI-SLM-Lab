#!/usr/bin/env python3
"""
G1 Credential Gate (CRG/CGI hard gate).

Scans plain text, HTML, and Office XML archives (.docx/.xlsx/.pptx) for hardcoded
credentials or private key headers.

Normalisation channels (v1.0.1):
  raw        -- file text as stored
  tagmerged  -- HTML tags removed WITHOUT inserting whitespace, so a token that
                was split across inline markup (e.g. ghp_<b>1234</b>5678) is
                re-joined before matching
  unescaped  -- HTML entities decoded (&#103;hp_..., &amp;)
  b64        -- long base64 runs decoded and re-scanned, so a token hidden in a
                data: URI or a pasted blob is still found

Redaction contract: on a hit the report contains only the rule name and the
location. It never echoes the matched substring, its prefix, or its length.

Exit codes:
  0  PASS
  2  BLOCKED_CREDENTIAL
  1  ERROR (bad arguments or unreadable input)
"""

import argparse
import base64
import binascii
import html
import json
import os
import re
import sys
import zipfile

PATTERNS = [
    ("GITHUB_CLASSIC_PAT", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("GITHUB_FINE_GRAINED_PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("GITHUB_SERVER_TOKEN", re.compile(r"ghs_[A-Za-z0-9]{20,}")),
    ("GITHUB_OAUTH_TOKEN", re.compile(r"gho_[A-Za-z0-9]{20,}")),
    ("OPENAI_OR_API_SK", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("AWS_ACCESS_KEY_ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

OFFICE_EXTS = {".docx", ".xlsx", ".pptx", ".pptm"}
OFFICE_XML_RE = re.compile(r"^(word|xl|ppt)/.*\.xml$", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]{0,400}>")
B64_RUN_RE = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")

MAX_B64_BYTES = 8 * 1024 * 1024


def scan_text(text, location, channel, hits, seen):
    for rule_name, pattern in PATTERNS:
        if pattern.search(text):
            key = (rule_name, location, channel)
            if key not in seen:
                seen.add(key)
                hits.append({"rule": rule_name, "location": location, "channel": channel})


def scan_channels(text, location, hits, seen, allow_b64=True):
    scan_text(text, location, "raw", hits, seen)

    merged = TAG_RE.sub("", text)
    if merged != text:
        scan_text(merged, location, "tagmerged", hits, seen)

    decoded_entities = html.unescape(merged)
    if decoded_entities != merged:
        scan_text(decoded_entities, location, "unescaped", hits, seen)

    if not allow_b64:
        return
    budget = MAX_B64_BYTES
    for match in B64_RUN_RE.finditer(text):
        if budget <= 0:
            break
        run = match.group(0)
        try:
            raw = base64.b64decode(run + "=" * (-len(run) % 4), validate=False)
        except (binascii.Error, ValueError):
            continue
        if not raw:
            continue
        budget -= len(raw)
        chunk = raw[:MAX_B64_BYTES].decode("latin-1", errors="ignore")
        scan_text(chunk, location + "#base64", "b64", hits, seen)


def scan_file(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = os.path.splitext(path)[1].lower()
    hits, seen = [], set()

    if ext in OFFICE_EXTS:
        try:
            with zipfile.ZipFile(path, "r") as zf:
                for member in zf.namelist():
                    if OFFICE_XML_RE.match(member):
                        raw = zf.read(member).decode("utf-8", errors="ignore")
                        scan_channels(raw, f"{path}::{member}", hits, seen, allow_b64=False)
        except zipfile.BadZipFile as exc:
            return {"gate": "G1_CREDENTIAL", "target": path, "status": "ERROR", "error": f"BadZipFile: {exc}"}
    else:
        with open(path, "rb") as handle:
            text = handle.read().decode("utf-8", errors="ignore")
        scan_channels(text, path, hits, seen)

    if hits:
        return {
            "gate": "G1_CREDENTIAL",
            "target": path,
            "status": "BLOCKED_CREDENTIAL",
            "admitted_events": 0,
            "hits": hits,
        }
    return {"gate": "G1_CREDENTIAL", "target": path, "status": "PASS", "hits": []}


def main():
    parser = argparse.ArgumentParser(description="CRG/CGI G1 credential gate (never echoes the secret)")
    parser.add_argument("files", nargs="*", help="Files to scan")
    parser.add_argument("--quiet", action="store_true", help="Only print failures")
    args = parser.parse_args()

    if not args.files:
        print("Usage: python3 gate_g1_secrets.py <file1> [file2 ...]", file=sys.stderr)
        return 1

    results, blocked = [], False
    for target in args.files:
        try:
            res = scan_file(target)
        except Exception as exc:  # noqa: BLE001 - fail closed, never print content
            res = {"gate": "G1_CREDENTIAL", "target": target, "status": "ERROR", "error": str(exc)}
        results.append(res)
        if res["status"] == "BLOCKED_CREDENTIAL":
            blocked = True
        if res["status"] == "ERROR":
            print(json.dumps({"gate": "G1_CREDENTIAL", "results": results}, ensure_ascii=False, indent=2))
            return 1

    report = {"gate": "G1_CREDENTIAL", "results": results}
    if not args.quiet or blocked:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
