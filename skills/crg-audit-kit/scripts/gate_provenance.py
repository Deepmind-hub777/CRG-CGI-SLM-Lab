#!/usr/bin/env python3
"""
Provenance gate (CRG/CGI hard gate) -- added in v1.0.1.

Why this exists: every other gate says PASS or FAIL about the bytes in front of
it. None of them can tell that the bytes are an older edit of the same product.
A green gate on a superseded build is worse than no gate at all, because it
manufactures confidence.

What it does
  fingerprint   Print a stable, comparable fingerprint: size, sha256, <title>,
                version strings, declared top-level bindings, embedded image
                count, embedded audio count.
  --against B   Compare the target with a baseline file and decide lineage:
                  SAME        identical sha256
                  AHEAD       target declares every binding the baseline does, plus more
                  SUPERSEDED  target declares strictly fewer bindings and is smaller
                  DIVERGED    each side has bindings the other lacks (two edit lines)
                  INCOMPARABLE  no bindings on either side (not a code document)
  --expect-version X   Fail if the literal version string X is absent.

Exit codes
  0  SAME / AHEAD, or fingerprint-only
  2  SUPERSEDED / DIVERGED / version missing
  1  ERROR
"""

import argparse
import hashlib
import json
import os
import re
import sys

BINDING_RE = re.compile(r"^(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=", re.MULTILINE)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
VERSION_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b")
IMAGE_RE = re.compile(r"data:image/")
AUDIO_RE = re.compile(r"(?:\.mp3|\.m4a|\.wav|new Audio\s*\(|<audio\b)")


def fingerprint(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")
    size = os.path.getsize(path)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
        text = handle.read()

    title = None
    match = TITLE_RE.search(text)
    if match:
        title = re.sub(r"\s+", " ", match.group(1)).strip()[:120]

    versions = []
    for candidate in VERSION_RE.findall(text[:4000]):
        if candidate not in versions:
            versions.append(candidate)

    bindings = sorted({m.group(1) for m in BINDING_RE.finditer(text)})
    return {
        "target": path,
        "bytes": size,
        "sha256": digest.hexdigest(),
        "title": title,
        "versions_in_head": versions[:8],
        "bindings": bindings,
        "binding_count": len(bindings),
        "embedded_images": len(IMAGE_RE.findall(text)),
        "embedded_audio": len(AUDIO_RE.findall(text)),
    }


def compare(target_fp, base_fp):
    if target_fp["sha256"] == base_fp["sha256"]:
        return {"status": "SAME", "missing": [], "extra": []}

    target_set = set(target_fp["bindings"])
    base_set = set(base_fp["bindings"])
    if not target_set and not base_set:
        return {"status": "INCOMPARABLE", "missing": [], "extra": []}

    missing = sorted(base_set - target_set)
    extra = sorted(target_set - base_set)

    if not missing and extra:
        status = "AHEAD"
    elif missing and not extra and target_fp["bytes"] < base_fp["bytes"]:
        status = "SUPERSEDED"
    elif missing and extra:
        status = "DIVERGED"
    else:
        # Same bindings but different bytes: an edit, not a new generation.
        status = "DIVERGED"
    return {"status": status, "missing": missing[:20], "extra": extra[:20]}


def main():
    parser = argparse.ArgumentParser(description="CRG/CGI provenance gate: fingerprint and lineage comparison")
    parser.add_argument("target", help="File under review")
    parser.add_argument("--against", help="Baseline file to compare the target with")
    parser.add_argument("--expect-version", help="Fail if this version string is absent from the head")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON only")
    args = parser.parse_args()

    try:
        target = fingerprint(args.target)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"gate": "PROVENANCE", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        return 1

    payload = {"gate": "PROVENANCE", "target": target}
    exit_code = 0

    if args.against:
        try:
            base = fingerprint(args.against)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"gate": "PROVENANCE", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
            return 1
        verdict = compare(target, base)
        payload["baseline"] = base
        payload["comparison"] = verdict
        if verdict["status"] in {"SUPERSEDED", "DIVERGED"}:
            exit_code = 2

    if args.expect_version:
        wanted = args.expect_version.lstrip("v")
        found = [v.lstrip("v") for v in target["versions_in_head"]]
        payload["expected_version"] = wanted
        payload["version_present"] = wanted in found
        if wanted not in found:
            exit_code = 2

    payload["status"] = payload.get("comparison", {}).get("status", "FINGERPRINT")

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps({k: v for k, v in payload.items() if k not in {"target", "baseline"}}, ensure_ascii=False, indent=2))
        print(json.dumps({"target_fingerprint": {k: target[k] for k in ("bytes", "sha256", "title", "binding_count", "embedded_images", "embedded_audio")}}, ensure_ascii=False, indent=2))
        if args.against:
            print(json.dumps({"baseline_fingerprint": {k: base[k] for k in ("bytes", "sha256", "title", "binding_count", "embedded_images", "embedded_audio")}}, ensure_ascii=False, indent=2))

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
