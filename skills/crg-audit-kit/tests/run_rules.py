#!/usr/bin/env python3
"""
Self-test for the rule engine (rules.yaml + gate_rules.py) and for the coverage
contract: every rule must name at least one case, and every named case must
exist in this file. A rule without a case is a rule nobody verified.

Run: python3 tests/run_rules.py
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
FIX = os.path.join(ROOT, "fixtures", "rules")
RESULTS = []


def run(script, *args):
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def check(name, got, expected, note=""):
    ok = got == expected
    RESULTS.append((ok, name, got, expected, note))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: got {got}, expected {expected} {note}".rstrip())


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()



def main():
    clean = os.path.join(FIX, "fixture_gis_v0.4_clean.html")
    mixed = os.path.join(FIX, "fixture_CMI-GIS-003-v04-map-fix.html")
    moved = os.path.join(FIX, "fixture_drift_default_view.html")
    pending = os.path.join(FIX, "fixture_compliance_pending.html")
    cut = os.path.join(FIX, "fixture_cut_mid_book.html")

    # --- ID-VERSION-ANCHORS
    check("pass_version_anchor_clean", run("gate_rules.py", "--target", clean, "--stage", "release",
          "--only", "ID-VERSION-ANCHORS")[0], 0)
    # 全套在 dev 阶段、无回执时：只应告警，不应阻断
    check("clean file, dev stage, no receipt: warn not block",
          run("gate_rules.py", "--target", clean, "--stage", "dev")[0], 0)
    rc, out, _ = run("gate_rules.py", "--target", mixed, "--stage", "release")
    check("regress_version_anchor_mixed", rc, 2)
    check("mixed reports the offending slots", "mixed generations" in out, True)
    check("mixed is only a warning on dev", run("gate_rules.py", "--target", mixed, "--stage", "dev")[0], 0)
    # 外部版本号不得误伤：正文里有 ODbL 1.0 / vintage 2019 / 2024，clean 仍须放行
    check("external version strings do not trip the anchor rule",
          run("gate_rules.py", "--target", clean, "--stage", "release", "--only", "ID-VERSION-ANCHORS")[0], 0)

    # --- STATE-DEFAULT-VIEW
    check("pass_default_view_same", run("gate_rules.py", "--target", clean, "--only", "STATE-DEFAULT-VIEW")[0], 0)
    check("regress_default_view_moved", run("gate_rules.py", "--target", moved, "--only", "STATE-DEFAULT-VIEW")[0], 2)

    # --- COMPLIANCE-PENDING (stage split is the point)
    check("dev_terms_pending_allowed", run("gate_rules.py", "--target", pending, "--stage", "dev",
          "--only", "COMPLIANCE-PENDING")[0], 0)
    check("regress_terms_pending_release", run("gate_rules.py", "--target", pending, "--stage", "release",
          "--only", "COMPLIANCE-PENDING")[0], 2)
    check("pass_terms_settled", run("gate_rules.py", "--target", clean, "--stage", "release",
          "--only", "COMPLIANCE-PENDING")[0], 0)

    # --- RECEIPT-FRESHNESS
    with tempfile.TemporaryDirectory() as tmp:
        live = sha(clean)
        fresh = os.path.join(tmp, "fresh.md")
        with open(fresh, "w", encoding="utf-8") as handle:
            handle.write(f"# 回执\n\n**防偽編號：** `{live[:16]}` / kit-v1.0.1\n")
        check("pass_receipt_fresh", run("gate_rules.py", "--target", clean, "--stage", "release",
              "--only", "RECEIPT-FRESHNESS", "--report", fresh)[0], 0)

        stale = os.path.join(tmp, "stale.md")
        with open(stale, "w", encoding="utf-8") as handle:
            handle.write("# 回执\n\n**防偽編號：** `deadbeefdeadbeef` / kit-v1.0.1\n")
        rc, out, _ = run("gate_rules.py", "--target", clean, "--stage", "release",
                         "--only", "RECEIPT-FRESHNESS", "--report", stale)
        check("regress_stale_receipt", rc, 2)
        check("stale names the failure mode", "STALE_RECEIPT" in out, True)

        nostamp = os.path.join(tmp, "nostamp.md")
        with open(nostamp, "w", encoding="utf-8") as handle:
            handle.write("# 回执\n\n无编号\n")
        check("regress_missing_receipt", run("gate_rules.py", "--target", clean, "--stage", "release",
              "--only", "RECEIPT-FRESHNESS", "--report", nostamp)[0], 2)
        check("no report at all is un-audited", run("gate_rules.py", "--target", clean, "--stage", "release",
              "--only", "RECEIPT-FRESHNESS")[0], 2)

    # --- 截断切片只测完整性，不拿来测默认态
    check("truncated slice fails integrity", run("gate_integrity.py", cut)[0], 2)
    rc, out, _ = run("gate_rules.py", "--target", cut, "--only", "STATE-DEFAULT-VIEW")
    check("truncated slice is not used for default-state assertions", "DEFAULT_VIEW not found" in out or rc == 0, True)

    # --- REPORT linter：口头转述与越权放行
    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good.md")
        with open(good, "w", encoding="utf-8") as handle:
            handle.write(f"# 回执\n\n**防偽編號：** `{sha(clean)[:16]}` / kit-v1.1.0\n\n"
                         "| G1 | rc=0 |\n| G2 | rc=0 |\n\n阻断项 0 条。\n")
        check("report with stamp and rc passes", run("gate_report.py", good, "--target", clean)[0], 0)

        verboten = os.path.join(tmp, "verboten.md")
        with open(verboten, "w", encoding="utf-8") as handle:
            handle.write("能发。\n")
        rc, out, _ = run("gate_report.py", verboten, "--target", clean)
        check("overriding release wording is a violation", rc, 2)
        check("violation is named", "OVERRIDE_RELEASE" in out, True)

        paraphrased = os.path.join(tmp, "paraphrase.md")
        with open(paraphrased, "w", encoding="utf-8") as handle:
            handle.write("凭证 0 命中，完整性 PASS。\n")
        check("prose without stamp or rc is un-audited",
              run("gate_report.py", paraphrased, "--target", clean)[0], 2)

        stale_r = os.path.join(tmp, "stale.md")
        with open(stale_r, "w", encoding="utf-8") as handle:
            handle.write("**防偽編號：** `deadbeefdeadbeef`\n\nrc=0\n")
        check("stale stamp is a violation", run("gate_report.py", stale_r, "--target", clean)[0], 2)

    # --- 靶标身份：夹具不得冒用真实交付物文件名（同名不同物 = 靶标标识伪造）
    import glob
    unnamed = [os.path.basename(p) for p in glob.glob(os.path.join(FIX, "*"))
               if not os.path.basename(p).startswith("fixture_")]
    check("fixtures are named as fixtures, never as deliverables", unnamed, [])

    # --- 覆盖率契约
    import yaml
    spec = yaml.safe_load(open(os.path.join(ROOT, "rules.yaml"), encoding="utf-8"))
    own_source = open(os.path.abspath(__file__), encoding="utf-8").read()
    missing_cases = []
    for rule in spec.get("rules", []):
        cases = rule.get("cases") or []
        if not cases:
            missing_cases.append(f"{rule['id']}: no cases declared")
        for case in cases:
            if case not in own_source:
                missing_cases.append(f"{rule['id']}: case {case} not implemented")
    check("every rule declares at least one implemented case", missing_cases, [])

    failed = [row for row in RESULTS if not row[0]]
    print()
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED:")
        for _, name, got, expected, note in failed:
            print(f"  - {name}: got {got}, expected {expected} {note}")
        return 1
    print("ALL_RULE_TESTS_PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
