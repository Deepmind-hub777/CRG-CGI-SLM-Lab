#!/usr/bin/env python3
"""六条自测：一条该过，五条该被拦。拦不住的，就是没装好。

    python3 tests/run.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "scripts" / "gate_claims.py"

CASES = [
    ("examples/good/claims.json", 0, None, "内容与片段对得上"),
    ("examples/bad-01-quote-not-in-line/claims.json", 1, "QUOTE_NOT_FOUND", "行号对、片段不在（地址有效≠内容支持）"),
    ("examples/bad-02-fake-precision/claims.json", 1, "PRECISION_UNSOURCED", "数字无回链"),
    ("examples/bad-03-self-sign/claims.json", 1, "SELF_SIGN", "正文里自我签"),
    ("examples/bad-04-stale-artifact/claims.json", 1, "STALE_ARTIFACT", "产物已变、清单是旧的"),
    ("examples/bad-05-note-self-sign/claims.json", 1, "SELF_SIGN_IN_NOTE", "自我签藏在说明字段里"),
]


def main() -> int:
    bad = 0
    for path, want_rc, want_code, desc in CASES:
        p = subprocess.run(
            [sys.executable, str(GATE), str(ROOT / path), "--root", str(ROOT)],
            capture_output=True, text=True,
        )
        got_code = want_code is None or want_code in p.stdout
        ok = p.returncode == want_rc and got_code
        bad += 0 if ok else 1
        mark = "OK  " if ok else "FAIL"
        code = want_code or "-"
        print(f"[{mark}] rc={p.returncode} (期望 {want_rc})  {code:<20} {desc}")
        if not ok:
            print(p.stdout.strip())
    print(f"\n{len(CASES) - bad}/{len(CASES)} 符合预期")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
