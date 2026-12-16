#!/usr/bin/env python3
"""
gate_rules.py — data-driven rule engine for the CRG audit kit.

The single source of truth is rules.yaml. This script only executes the
assertions declared there; it never invents a verdict the rule did not declare.

Design invariants (see SKILL.md §4.5):
  1. Anchored extraction only. Identity slots are declared per rule; the
     engine never scans the whole file for version strings.
  2. Stage-aware verdicts. dev may warn where release must block.
  3. Static-unprovable != pass. A slot filled by runtime JS (tr(...), fetch)
     cannot be proven by static regex; release blocks unless a fresh rendered
     receipt is supplied. A missing slot is never silently skipped.
  4. Receipt freshness. Any rendered/report receipt must name the live sha256;
     an old receipt is STALE, not evidence.

Exit codes: 0 clean/warn-only, 2 blocked, 1 usage/environment error.
"""

import argparse
import hashlib
import json
import os
import re
import sys

import yaml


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
    """Return the value plus where it came from (line + surrounding bytes)."""
    match = re.search(pattern, text, re.S)
    if not match:
        return None
    value = (match.group(1) if match.groups() else match.group(0)).strip()
    start, end = match.start(), match.end()
    line = text.count("\n", 0, start) + 1
    excerpt = " ".join(text[max(0, start - 24):end + 24].split())
    return {"value": value, "line": line, "excerpt": excerpt[:180]}


def locate_js_assignment(text, dom_id):
    """Find a runtime text assignment to a DOM id, e.g. $("brand").textContent = tr(...).

    Returns the right-hand side and whether it is a static string literal.
    A call/variable RHS (tr("atlasVersion"), data.brand) is dynamic-unresolved:
    the static gate cannot know the rendered value.
    """
    if not dom_id:
        return None
    ident = re.escape(dom_id)
    pattern = (
        r'(?:\$\(\s*["\']#?' + ident + r'["\']\s*\)|'
        r'getElementById\(\s*["\']' + ident + r'["\']\s*\)|'
        r'querySelector\(\s*["\']#' + ident + r'["\']\s*\))'
        r'\s*\.?\s*(?:textContent|innerText)\s*=\s*([^;\n]{1,140})'
    )
    match = re.search(pattern, text)
    if not match:
        return None
    rhs = match.group(1).strip()
    line = text.count("\n", 0, match.start()) + 1
    literal = re.match(r'^["\']([^"\']{1,80})["\']\s*$', rhs)
    return {
        "rhs": rhs[:120],
        "literal": literal.group(1) if literal else None,
        "line": line,
        "excerpt": " ".join(text[max(0, match.start() - 20):match.end() + 20].split())[:180],
    }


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


def load_rendered_report(path, target):
    """Load a browser-rendered receipt and verify it names the live target sha."""
    if not path:
        return None, None
    if not os.path.isfile(path):
        return None, f"rendered report not found: {path}"
    try:
        data = json.load(open(path, encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return None, f"rendered report is not JSON: {exc}"
    live = sha256_of(target)
    claimed = str(data.get("target_sha256", ""))
    if not (live.startswith(claimed[:16]) or claimed.startswith(live[:16])):
        data["_stale"] = True
        data["_live_sha256"] = live
    return data, None


def check_identity_version(spec, text, target, rendered):
    found, evidence, unverified = {}, {}, []
    for slot, anchor in spec.get("anchors", {}).items():
        if anchor.get("source") == "path":
            hit = locate(anchor["pattern"], os.path.basename(target))
            found[slot] = hit["value"] if hit else None
            evidence[slot] = {"source": "path", "line": 1,
                              "excerpt": os.path.basename(target)}
            continue

        hit = locate(anchor["pattern"], text)
        if hit and hit["value"]:
            found[slot] = hit["value"]
            evidence[slot] = {"source": "static", "line": hit["line"], "excerpt": hit["excerpt"]}
            continue

        js = locate_js_assignment(text, anchor.get("id") or slot)
        if js and js["literal"] is not None:
            found[slot] = js["literal"]
            evidence[slot] = {"source": "js-literal", "line": js["line"], "excerpt": js["excerpt"]}
            continue

        # Static HTML is empty and the JS assignment is dynamic (or absent).
        rendered_value = None
        if rendered and not rendered.get("_stale") and isinstance(rendered.get("slots"), dict):
            # Receipt keys may be either the rule slot id (title_h1) or the DOM id (title).
            rendered_value = rendered["slots"].get(slot) or rendered["slots"].get(anchor.get("id"))
        if rendered_value:
            found[slot] = rendered_value
            evidence[slot] = {"source": "rendered", "line": None, "excerpt": str(rendered_value)[:180]}
            continue

        if js:
            evidence[slot] = {"source": "dynamic-unresolved", "line": js["line"], "excerpt": js["excerpt"],
                              "js_rhs": js["rhs"]}
            unverified.append(slot)
        else:
            evidence[slot] = {"source": "absent", "line": None, "excerpt": None}
            unverified.append(slot)
        found[slot] = None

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
              "evidence": evidence, "unverified_slots": unverified}

    if rendered and rendered.get("_stale"):
        return "fail", "STALE_RENDERED_RECEIPT: rendered report sha does not match live target", detail
    if len(distinct) > 1:
        return "fail", f"mixed generations across identity slots: {groups}", detail
    if unverified:
        parts = []
        for slot in unverified:
            if evidence[slot].get("source") == "absent":
                parts.append(f"{slot} absent from both static HTML and rendered DOM")
            else:
                parts.append(f"{slot} empty in static HTML and filled at runtime (JS value unresolved)")
        return "fail", (
            "IDENTITY_SLOT_UNVERIFIED: " + "; ".join(parts) +
            "; supply a fresh --rendered-report (browser DOM receipt) to prove it"
        ), detail
    if not tokens:
        return "warn", "no version token found in any identity slot", detail
    return "pass", f"single generation {list(distinct)[0]}", detail


def check_default_state(spec, text, target, stage, rendered):
    expected = spec.get("expect")
    detail = {"expect": expected}

    # 1) Explicit constant path (legacy / clean fixtures).
    pattern = spec.get("pattern")
    if pattern:
        match = re.search(pattern, text)
        if match:
            value = match.group(1)
            detail["found"] = value
            if value != expected:
                return "fail", f"default view moved: {value} != {expected}", detail
            return "pass", f"default view unchanged: {value}", detail

    # 2) Static no-hash branch signals (tab=N / reading=true inside if(!location.hash...)).
    branch_pattern = spec.get("initial_branch_pattern")
    baseline = (spec.get("baseline") or {}).get(expected, {})
    static_signals = {}
    if branch_pattern:
        branch = re.search(branch_pattern, text, re.S)
        if branch:
            body = branch.group(1)
            if re.search(spec.get("signals", {}).get("reading_true", r"reading\s*=\s*true"), body):
                static_signals["reading"] = True
            elif re.search(r"reading\s*=\s*false", body):
                static_signals["reading"] = False
            tab_match = re.search(spec.get("signals", {}).get("tab", r"tab\s*=\s*(\d)"), body)
            if tab_match:
                static_signals["tab"] = int(tab_match.group(1))
    detail["static_signals"] = static_signals

    contradiction = []
    if baseline:
        if static_signals.get("reading") is True and baseline.get("reading") is False:
            contradiction.append("reading=true in no-hash branch vs baseline reading=false")
        if static_signals.get("tab") is not None and baseline.get("tab") is not None \
                and static_signals["tab"] != baseline["tab"]:
            contradiction.append(f"tab={static_signals['tab']} vs baseline tab={baseline['tab']}")
    if contradiction:
        return "fail", "DEFAULT_VIEW_MOVED_STATIC: " + "; ".join(contradiction), detail

    if static_signals and baseline:
        return "pass", f"static no-hash branch matches baseline {expected}: {static_signals}", detail

    # 3) Browser-rendered receipt is the authoritative fallback for dynamic UIs.
    if rendered and rendered.get("_stale"):
        return "fail", "STALE_RENDERED_RECEIPT: rendered report sha does not match live target", detail
    if rendered:
        if rendered.get("hash") not in ("", None):
            return ("fail",
                    "RENDERED_REPORT_NOT_DEFAULT: receipt was captured with a hash; "
                    "default first screen must be opened with no hash", detail)
        value = rendered.get("default_view")
        detail["rendered_default_view"] = value
        if value == expected:
            return "pass", f"rendered default view matches {expected}", detail
        signals = rendered.get("rendered_signals") or {}
        detail["rendered_signals"] = signals
        active_nav = signals.get("activeNav") or []
        has_signal = signals.get("tab") is not None or signals.get("reading") is not None or bool(active_nav)
        if baseline and has_signal:
            contradiction = []
            if signals.get("reading") is True and baseline.get("reading") is False:
                contradiction.append("rendered reading=true vs baseline reading=false")
            if signals.get("tab") is not None and baseline.get("tab") is not None \
                    and signals["tab"] != baseline["tab"]:
                contradiction.append(f"rendered tab={signals['tab']} vs baseline tab={baseline['tab']}")
            expect_nav = baseline.get("active_nav_contains")
            if expect_nav and active_nav and not any(expect_nav in str(n) for n in active_nav):
                contradiction.append(
                    f"active nav {active_nav} does not contain baseline '{expect_nav}'")
            if contradiction:
                return "fail", "DEFAULT_VIEW_MOVED_RENDERED: " + "; ".join(contradiction), detail
            return "pass", f"rendered signals match baseline {expected}: {signals}", detail
        if value:
            return "fail", f"default view moved (rendered): {value} != {expected}", detail
        # Receipt exists but carries neither a view verdict nor usable signals.
        if stage == "release":
            return ("fail",
                    "DEFAULT_VIEW_UNVERIFIED: rendered receipt lacks default_view or "
                    "tab/reading signals; it cannot prove the first screen", detail)
        return "warn", "rendered receipt insufficient on dev", detail

    # 4) Nothing statically provable. Release must not pass on a guess.
    if stage == "release":
        return ("fail",
                "DEFAULT_VIEW_UNVERIFIED: no static default-view signal and no fresh "
                "--rendered-report; release cannot prove the first screen", detail)
    return "warn", "DEFAULT_VIEW_UNVERIFIED on dev: supply --rendered-report before release", detail


def check_field_state(spec, text, target, stage):
    values = [m.group(1) for m in re.finditer(spec["pattern"], text)]
    key = "forbid_at_release" if stage == "release" else "forbid_at_dev"
    forbidden = set(spec.get(key) or [])
    detail = {"values": values, "forbidden_at_stage": sorted(forbidden)}
    if not values:
        return "pass", "no compliance field present", detail
    hits = [v for v in values if v in forbidden]
    if hits:
        return "fail", f"{len(hits)} field(s) still {sorted(set(hits))} at {stage}", detail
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


def run_rule(rule, text, target, stage, report_path, rendered):
    spec = rule.get("check", {})
    kind = spec.get("type")
    if kind == "identity_version":
        outcome = check_identity_version(spec, text, target, rendered)
    elif kind == "default_state":
        outcome = check_default_state(spec, text, target, stage, rendered)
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
    parser.add_argument("--rendered-report", help="Browser-rendered DOM receipt (slots + default_view + sha)")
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

    rendered, rendered_error = load_rendered_report(args.rendered_report, args.target)
    if rendered_error and args.rendered_report:
        print(json.dumps({"gate": "RULES", "status": "ERROR", "error": rendered_error}, ensure_ascii=False))
        return 1

    text = open(args.target, encoding="utf-8", errors="ignore").read()
    results = []
    for rule in spec.get("rules", []):
        if args.only and rule["id"] not in args.only:
            continue
        results.append(run_rule(rule, text, args.target, args.stage, args.report, rendered))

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
        "rendered_report": args.rendered_report,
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
