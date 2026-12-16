#!/usr/bin/env python3
"""
Rule engine: read rules.yaml, execute the assertions, return a verdict.

Why a data-driven engine instead of another hand-written gate: a rule that lives
only in prose has to be re-typed on the generation side and re-coded on the gate
side, which is two copies drifting apart. Here the rule is data; the engine is
the only place that knows how to run it.

Two design points that came out of red-team review:

1. Anchored extraction, never whole-file scanning. Every rule states the identity
   slots it may read (filename / title / brand / footer). Legit external version
   strings such as ODbL 1.0 or dataset vintages therefore never trip the gate.

2. Stage-aware verdicts. A rule declares on_fail per stage. "Terms pending"
   blocks release but only warns on dev; otherwise every routine commit dies.

Exit codes: 0 pass (warnings allowed) · 2 blocked · 1 usage or environment error.
"""

import argparse
import hashlib
import json
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    print(json.dumps({"gate": "RULES", "status": "ERROR",
                      "error": "PyYAML not installed; pip install pyyaml"}, ensure_ascii=False))
    sys.exit(1)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def first_group(pattern, text):
    match = re.search(pattern, text, re.S)
    if not match:
        return None
    return (match.group(1) if match.groups() else match.group(0)).strip()


def locate(pattern, text):
    """Return the value, plus where it came from (line + surrounding bytes).

    A verdict must be able to point at the source it read, otherwise a
    disagreement about "where did this value come from" cannot be settled
    without handing the file back and forth.
    """
    match = re.search(pattern, text, re.S)
    if not match:
        return None
    value = (match.group(1) if match.groups() else match.group(0)).strip()
    start, end = match.start(), match.end()
    line = text.count("\n", 0, start) + 1
    excerpt = " ".join(text[max(0, start - 24):end + 24].split())
    return {"value": value, "line": line, "excerpt": excerpt[:180]}


def normalise(token):
    token = token.lower().replace("v", "")
    if token.startswith("0") and len(token) > 1 and token[1].isdigit():
        token = token[1:]
    return token


def group_of(token, forms):
    canon = normalise(token)
    for group, members in (forms or {}).items():
        if canon in {normalise(m) for m in members}:
            return group
    return canon


def check_identity_version(spec, text, target):
    found, evidence = {}, {}
    for slot, anchor in spec.get("anchors", {}).items():
        scope = os.path.basename(target) if anchor.get("source") == "path" else text
        hit = locate(anchor["pattern"], scope)
        found[slot] = hit["value"] if hit else None
        evidence[slot] = {"source": anchor.get("source", "content"),
                          "line": hit["line"] if hit else None,
                          "excerpt": hit["excerpt"] if hit else None}
    tokens = {}
    token_re = spec.get("token_pattern", r"v?\d+(?:\.\d+)*")
    for slot, value in found.items():
        if not value:
            continue
        match = re.search(token_re, value)
        if match:
            tokens[slot] = match.group(0)
    groups = {slot: group_of(tok, spec.get("forms")) for slot, tok in tokens.items()}
    distinct = set(groups.values())
    detail = {"anchors": found, "tokens": tokens, "groups": groups,
              "evidence": evidence}
    if not tokens:
        return "warn", "no version token found in any identity slot", detail
    if len(distinct) > 1:
        return "fail", f"mixed generations across identity slots: {groups}", detail
    return "pass", f"single generation {list(distinct)[0]}", detail


def check_default_state(spec, text, target):
    value = first_group(spec["pattern"], text)
    expected = spec.get("expect")
    if value is None:
        return "warn", "DEFAULT_VIEW not found in target", {"expect": expected}
    if value != expected:
        return "fail", f"default view moved: {value} != {expected}", {"found": value, "expect": expected}
    return "pass", f"default view unchanged: {value}", {"found": value}


def check_field_state(spec, text, target, stage):
    values = [m.group(1) for m in re.finditer(spec["pattern"], text)]
    key = "forbid_at_release" if stage == "release" else "forbid_at_dev"
    forbidden = set(spec.get(key) or [])
    detail = {"values": values, "forbidden_at_stage": sorted(forbidden)}
    if not values:
        return "pass", "no compliance field present", detail
    hits = [v for v in values if v in forbidden]
    if hits:
        return "fail", f"{hits} still pending at {stage}", detail
    return "pass", f"{len(values)} field(s), none forbidden at {stage}", detail


def check_receipt_freshness(spec, text, target, report_path):
    detail = {}
    if not report_path or not os.path.isfile(report_path):
        return "fail", "no report supplied: conclusion is un-audited", detail
    report = open(report_path, encoding="utf-8").read()
    stamp_field = spec.get("report_field", "防偽編號")
    if stamp_field not in report:
        return "fail", f"report lacks {stamp_field}", detail
    claimed = re.search(r"`?([0-9a-f]{8,64})`?", report)
    live = sha256_of(target)
    detail = {"target_sha256": live, "claimed_prefix": claimed.group(1) if claimed else None}
    if not claimed:
        return "fail", "report states no sha256: nothing to verify against", detail
    if not live.startswith(claimed.group(1)) and claimed.group(1) not in report:
        return "fail", f"STALE_RECEIPT: receipt sha {claimed.group(1)[:16]} != live {live[:16]}", detail
    if live[:16] not in report:
        return "fail", f"STALE_RECEIPT: report carries no live sha {live[:16]}", detail
    return "pass", f"receipt matches live sha {live[:16]}", detail


def run_rule(rule, text, target, stage, report_path):
    spec = rule.get("check", {})
    kind = spec.get("type")
    if kind == "identity_version":
        outcome = check_identity_version(spec, text, target)
    elif kind == "default_state":
        outcome = check_default_state(spec, text, target)
    elif kind == "field_state":
        outcome = check_field_state(spec, text, target, stage)
    elif kind == "receipt_freshness":
        outcome = check_receipt_freshness(spec, text, target, report_path)
    else:
        outcome = ("warn", f"unknown check type {kind}", {})

    status, message, detail = outcome
    policy = (rule.get("on_fail") or {}).get(stage, "warn")
    severity = {"pass": "pass", "warn": "warn", "fail": policy}[status]
    return {
        "id": rule["id"],
        "claim": rule.get("claim", ""),
        "stage": stage,
        "result": status,
        "severity": severity,
        "message": message,
        "detail": detail,
    }


def main():
    parser = argparse.ArgumentParser(description="CRG rule engine (single source of truth)")
    parser.add_argument("--target", required=True)
    parser.add_argument("--rules", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.yaml"))
    parser.add_argument("--stage", choices=["dev", "release"], default="dev")
    parser.add_argument("--report", help="Report file carrying the receipt stamp (for RECEIPT-FRESHNESS)")
    parser.add_argument("--only", nargs="*", help="Run only these rule ids")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    try:
        spec = yaml.safe_load(open(args.rules, encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"gate": "RULES", "status": "ERROR", "error": str(exc)}, ensure_ascii=False))
        return 1

    if not os.path.isfile(args.target):
        print(json.dumps({"gate": "RULES", "status": "ERROR",
                          "error": f"target not found: {args.target}"}, ensure_ascii=False))
        return 1

    text = open(args.target, encoding="utf-8", errors="ignore").read()
    results = []
    for rule in spec.get("rules", []):
        if args.only and rule["id"] not in args.only:
            continue
        results.append(run_rule(rule, text, args.target, args.stage, args.report))

    blocked = [r for r in results if r["severity"] == "block"]
    warned = [r for r in results if r["severity"] == "warn"]
    verdict = "blocked" if blocked else ("warn" if warned else "clean")

    payload = {
        "gate": "RULES",
        "rules_version": spec.get("version"),
        "stage": args.stage,
        "target": args.target,
        "sha256": sha256_of(args.target),
        "verdict": verdict,
        "rules": results,
        "note": "clean means no rule objected; release authority stays with the human",
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    return 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
