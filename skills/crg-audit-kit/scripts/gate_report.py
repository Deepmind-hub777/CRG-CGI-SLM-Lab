#!/usr/bin/env python3
"""
Report linter: a conclusion without a receipt, or a conclusion that blesses a
release, is not an audit result.

Two things this exists to stop, both observed in real handoffs:

1. Plain-language paraphrase instead of raw receipts. If the report does not
   carry the target's sha256 and at least one gate return code, it is un-audited,
   no matter how confident the prose sounds.
2. The reflex "能发 / 可以发布" in the first line, written before the visual pass
   and the dependency check were done. Release authority belongs to a human; a
   gate can only say "no objection".

Usage:
  python3 scripts/gate_report.py report.md --target deliverable.html

Exit: 0 clean · 2 violations · 1 usage error
"""

import argparse
import hashlib
import json
import os
import re
import sys

STAMP_RE = re.compile(r"防偽編號[^\n]{0,80}?([0-9a-f]{8,64})")
RC_RE = re.compile(r"\brc[=＝:：\s]+([0-9])|退出码|returncode|\.json", re.I)

# 放行措辞：出现即等于越权，除非它出现在禁令说明、引文或代码块里
RELEASE_PHRASES = [
    "可以发布", "能直接发布", "能发", "可发布", "可以上线", "可直接上线",
    "通过验收", "验收合格", "可以直接用",
]

NEUTRALISERS = ["不得", "禁止", "不许", "严禁", "越权", "收回", "不能", "不等于", "≠"]


def strip_exempt(text):
    """去掉代码块与引用行，避免把'引述禁令'误判成'下达放行'。"""
    text = re.sub(r"```.*?```", "\n", text, flags=re.S)
    lines = [line for line in text.splitlines() if not line.lstrip().startswith(">")]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Lint an audit report for un-audited claims")
    parser.add_argument("report")
    parser.add_argument("--target", help="File the report claims to have audited")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    if not os.path.isfile(args.report):
        print(json.dumps({"gate": "REPORT", "status": "ERROR", "error": "report not found"}, ensure_ascii=False))
        return 1

    text = open(args.report, encoding="utf-8").read()
    violations = []
    details = {}

    # 1. 回执指纹
    stamp = STAMP_RE.search(text)
    details["stamp"] = stamp.group(1) if stamp else None
    if not stamp:
        violations.append("MISSING_RECEIPT_STAMP: 报告没有防偽編號，等于未审")
    elif args.target and os.path.isfile(args.target):
        live = hashlib.sha256(open(args.target, "rb").read()).hexdigest()
        details["live_sha256"] = live
        if not live.startswith(stamp.group(1)) and live[:16] not in text:
            violations.append(
                f"STALE_RECEIPT: 报告写 {stamp.group(1)[:16]}，目标当前为 {live[:16]}"
            )

    # 2. 至少一条闸门退出码
    if not RC_RE.search(text):
        violations.append("NO_GATE_RETURNCODE: 报告没有记录任何闸门退出码，结论无机器依据")

    # 3. 放行措辞
    scanned = strip_exempt(text)
    for paragraph in scanned.split("\n"):
        lowered = paragraph
        for phrase in RELEASE_PHRASES:
            if phrase in lowered and not any(n in lowered for n in NEUTRALISERS):
                violations.append(f"OVERRIDE_RELEASE: 「{phrase}」为放行措辞，权柄在人（宪制 C1）")
                break

    payload = {
        "gate": "REPORT",
        "report": args.report,
        "target": args.target,
        "status": "VIOLATION" if violations else "PASS",
        "violations": sorted(set(violations)),
        "detail": details,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    return 2 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
