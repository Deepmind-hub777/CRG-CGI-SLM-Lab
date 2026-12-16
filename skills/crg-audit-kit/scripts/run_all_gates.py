#!/usr/bin/env python3
"""
Run the whole gate set in one shot and emit a single JSON receipt.

This exists so that CI and humans get the *same* composition: same order, same
skipped-gate semantics, same verdict vocabulary. A wrapper that decides its own
order is a second bookkeeping system (constitution C4).

Inputs
  --files a.html b.csv        files for G1 and G2
  --baseline base.html        optional, enables G4
  --lock manifest.json        optional, enables G5 inside G2
  --strict                    integrity warnings become failures
  --arith "<args>"            repeatable; one gate_arithmetic.py invocation each
  --json-out path             where to write the receipt (default: stdout only)

Exit codes
  0  clean        every requested gate returned 0
  2  blocked      at least one gate returned 2
  1  error        a gate returned 1 (bad usage / missing dependency)
"""

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def call(script, args):
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, script), *args],
        capture_output=True, text=True,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def main():
    parser = argparse.ArgumentParser(description="Run all CRG audit gates and emit one receipt")
    parser.add_argument("--files", nargs="+", required=True)
    parser.add_argument("--baseline")
    parser.add_argument("--lock")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--arith", action="append", default=[])
    parser.add_argument("--json-out")
    args = parser.parse_args()

    version = "1.0.1"
    version_path = os.path.join(os.path.dirname(HERE), "VERSION")
    if os.path.isfile(version_path):
        version = open(version_path, encoding="utf-8").read().strip()

    entries = []

    def record(gate, rc, stdout, stderr, note=None):
        entry = {
            "gate": gate,
            "rc": rc,
            "status": "clean" if rc == 0 else ("blocked" if rc == 2 else ("skipped" if rc == "skipped" else "error")),
        }
        if note:
            entry["note"] = note
        if rc == 2:
            entry["detail"] = _extract(stdout)
        entries.append(entry)

    # G1
    rc, out, err = call("gate_g1_secrets.py", args.files)
    record("G1_SECRETS", rc, out, err)

    # G2
    g2_args = list(args.files)
    if args.lock:
        g2_args = ["--sha256-lock", args.lock] + g2_args
    if args.strict:
        g2_args = ["--strict"] + g2_args
    rc, out, err = call("gate_integrity.py", g2_args)
    record("G2_INTEGRITY", rc, out, err)

    # G3
    if args.arith:
        rc = 0
        for invocation in args.arith:
            sub_rc, out, err = call("gate_arithmetic.py", invocation.split())
            if sub_rc != 0:
                rc = sub_rc
        record("G3_ARITHMETIC", rc, "", "", note=f"{len(args.arith)} computation(s)")
    else:
        record("G3_ARITHMETIC", "skipped", "", "", note="no arithmetic requested; recorded as skipped, not passed")

    # G4
    if args.baseline:
        rc = 0
        last_out = ""
        for target in args.files:
            sub_rc, out, err = call("gate_provenance.py", [target, "--against", args.baseline, "--json"])
            last_out = out
            if sub_rc != 0:
                rc = sub_rc
        record("G4_PROVENANCE", rc, last_out, "", note=f"baseline {args.baseline}")
    else:
        record("G4_PROVENANCE", "skipped", "", "", note="no baseline assigned; generation comparison not performed")

    blocked = any(e["status"] == "blocked" for e in entries)
    errored = any(e["status"] == "error" for e in entries)
    verdict = "blocked" if blocked else ("error" if errored else "clean")

    receipt = {
        "kit": "crg-audit-kit",
        "version": version,
        "verdict": verdict,
        "gates": entries,
        "note": "clean means no gate raised a problem; it does not mean approved for release",
    }

    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(receipt, handle, ensure_ascii=False, indent=2)

    if blocked:
        return 2
    if errored:
        return 1
    return 0


def _extract(stdout):
    """Pull the issues list out of a gate's JSON so the receipt stays compact."""
    try:
        payload = json.loads(stdout)
    except Exception:  # noqa: BLE001
        return stdout.splitlines()[-1][:200] if stdout else ""
    if isinstance(payload, dict) and "files" in payload:
        return [i for f in payload["files"] for i in f.get("issues", [])][:10]
    return payload


if __name__ == "__main__":
    sys.exit(main())
