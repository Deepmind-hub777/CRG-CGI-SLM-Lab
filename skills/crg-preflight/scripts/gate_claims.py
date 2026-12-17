#!/usr/bin/env python3
"""写前三问 · 自检门禁（生成侧）

只做机械能判的事：
  1. confirmed 必须带原文片段，且片段必须逐字出现在所指那一行（忽略空白）
  2. inferred 必须有 basis 与 if_wrong，且不许绝对化措辞
  3. unknown 必须写清缺什么
  4. 任何数字必须挂 file: 或 url: 回链
  5. 不许自我签（"已验证""可以发布"之类）

不判断"这句话该不该说"——那归人。

用法：
    python3 gate_claims.py claims.json [--root .] [--stage dev|release] [--json]

退出码：0 可交 / 1 不可交 / 2 清单本身写错
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ABSOLUTE = (
    "一定", "必然", "必定", "肯定", "毫无疑问", "毋庸置疑",
    "已经证明", "绝对", "从不会", "从不", "百分之百",
)
SELF_SIGN = (
    "已验证", "已核过", "已核对", "已复算", "可以发布", "可以上线",
    "建议合并", "建议合入", "通过验收", "已通过", "问题不大", "没问题",
)
LEVELS = ("confirmed", "inferred", "unknown")


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, str, str, str]] = []  # (level, code, cid, msg)

    def block(self, code: str, cid: str, msg: str) -> None:
        self.items.append(("BLOCK", code, cid, msg))

    def warn(self, code: str, cid: str, msg: str) -> None:
        self.items.append(("WARN", code, cid, msg))

    def ok(self, cid: str, msg: str) -> None:
        self.items.append(("OK", "", cid, msg))

    @property
    def blocked(self) -> bool:
        return any(i[0] == "BLOCK" for i in self.items)


def norm(s: str) -> str:
    """比对用的归一：去掉所有空白。"""
    return re.sub(r"\s+", "", s)


def parse_evidence(ev: str) -> tuple[str, str, int | None]:
    if ev.startswith("file:"):
        rest = ev[5:]
        path, _, num = rest.rpartition(":")
        if not num.isdigit():
            return "badformat", rest, None
        return "file", path, int(num)
    for p in ("url:", "cmd:", "zip:"):
        if ev.startswith(p):
            return p[:-1], ev[len(p):], None
    return "badformat", ev, None


def has_digit(text: str) -> bool:
    return bool(re.search(r"\d", text))


def check_claim(c: dict, cid: str, r: Report, root: Path, stage: str) -> None:
    level = c.get("level")
    text = c.get("text", "") or ""

    if level not in LEVELS:
        r.block("BAD_LEVEL", cid, f"等级必须是 {'/'.join(LEVELS)}，实际是 {level!r}")
        return

    evidence = c.get("evidence") or []
    if isinstance(evidence, str):
        evidence = [evidence]

    # 数字必须有回链（三级都适用）
    if has_digit(text) and not any(parse_evidence(e)[0] in ("file", "url") for e in evidence):
        r.block("PRECISION_UNSOURCED", cid, f"出现数字但无 file:/url: 回链：{text[:40]}")

    # 自我签（三级都适用）
    hit = [w for w in SELF_SIGN if w in text]
    if hit:
        r.block("SELF_SIGN", cid, f"生成侧不许自我签：{hit}")

    if level == "confirmed":
        if not evidence:
            r.block("CONFIRMED_NO_EVIDENCE", cid, "confirmed 没有任何回链")
            return
        quote = (c.get("quote") or "").strip()
        if not quote:
            r.block("CONFIRMED_NO_QUOTE", cid, "confirmed 缺 quote：行号对不等于这句话被那一行支持")
            return
        matched = False
        for e in evidence:
            kind, target, line_no = parse_evidence(e)
            if kind == "url":
                r.warn("UNVERIFIABLE_OFFLINE", cid, f"外部链接离线不可核，需人工确认：{target}")
                continue
            if kind in ("cmd", "zip"):
                continue
            if kind == "badformat":
                r.block("EVIDENCE_BAD_FORMAT", cid, f"回链写法不认识：{e}")
                continue
            p = (root / target).resolve() if not Path(target).is_absolute() else Path(target)
            if not p.exists():
                r.block("FILE_MISSING", cid, f"文件不存在：{target}")
                continue
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            if line_no is None or line_no < 1 or line_no > len(lines):
                r.block("LINE_OOR", cid, f"行号越界：{target} 共 {len(lines)} 行，指向第 {line_no} 行")
                continue
            if norm(quote) in norm(lines[line_no - 1]):
                matched = True
        if matched:
            r.ok(cid, "confirmed，片段命中该行")
        elif not any(i[2] == cid and i[0] == "BLOCK" for i in r.items):
            r.block("QUOTE_NOT_FOUND", cid, f"quote 不在所指行：{quote[:40]!r}")
        return

    if level == "inferred":
        if not (c.get("basis") or "").strip():
            r.block("INFER_NO_BASIS", cid, "inferred 缺 basis")
        if not (c.get("if_wrong") or "").strip():
            r.block("INFER_NO_IF_WRONG", cid, "inferred 缺 if_wrong")
        bad = [w for w in ABSOLUTE if w in text]
        if bad:
            if stage == "release":
                r.block("ABSOLUTE_IN_INFERRED", cid, f"推断里出现绝对化措辞：{bad}")
            else:
                r.warn("ABSOLUTE_IN_INFERRED", cid, f"推断里出现绝对化措辞（release 会挡）：{bad}")
        if not bad and (c.get("basis") or "").strip() and (c.get("if_wrong") or "").strip():
            r.ok(cid, "inferred，依据与代价齐备")
        return

    if level == "unknown":
        if not (c.get("missing") or "").strip():
            r.block("UNKNOWN_NO_MISSING", cid, "unknown 必须写清缺什么")
        else:
            r.ok(cid, "unknown，缺口已写明")


def main() -> int:
    ap = argparse.ArgumentParser(description="生成侧自检：这份主张清单能不能交")
    ap.add_argument("manifest", help="claims.json")
    ap.add_argument("--root", default=".", help="解析 file: 回链的根目录")
    ap.add_argument("--stage", default="dev", choices=("dev", "release"))
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    a = ap.parse_args()

    try:
        m = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"[写前三问] 清单读不出：{exc}", file=sys.stderr)
        return 2

    claims = m.get("claims") or []
    if not isinstance(claims, list) or not claims:
        print("[写前三问] claims 为空", file=sys.stderr)
        return 2

    root = Path(a.root)
    r = Report()
    seen: set[str] = set()
    for idx, c in enumerate(claims, 1):
        cid = str(c.get("id") or f"#{idx}")
        if cid in seen:
            r.block("DUPLICATE_ID", cid, "主张 id 重复")
        seen.add(cid)
        check_claim(c, cid, r, root, a.stage)

    artifact = m.get("artifact")
    if artifact and not (root / artifact).exists():
        r.block("ARTIFACT_MISSING", "-", f"清单声明的产物不存在：{artifact}")

    # 顺序三：防重放——清单绑定的产物哈希必须对得上当下的字节
    claimed_sha = (m.get("artifact_sha256") or "").strip().lower()
    if claimed_sha and artifact and (root / artifact).exists():
        live = hashlib.sha256((root / artifact).read_bytes()).hexdigest()
        if live != claimed_sha:
            r.block(
                "STALE_ARTIFACT", "-",
                f"产物已变，清单是旧的：清单记 {claimed_sha[:16]}，现在 {live[:16]}",
            )
        else:
            r.ok("-", "产物哈希与清单一致")

    # 顺序二：自我签不许藏在清单的说明字段里（只扫正文是最常见的漏点）
    for field in ("note", "summary", "conclusion", "conclusion_text"):
        val = m.get(field)
        if isinstance(val, str):
            hit = [w for w in SELF_SIGN if w in val]
            if hit:
                r.block("SELF_SIGN_IN_NOTE", "-", f"说明字段「{field}」里有自我签：{hit}")

    blocked = sum(1 for i in r.items if i[0] == "BLOCK")
    warned = sum(1 for i in r.items if i[0] == "WARN")

    if a.json:
        out = {
            "gate": "PREFLIGHT_CLAIMS",
            "manifest": a.manifest,
            "artifact": artifact,
            "stage": a.stage,
            "status": "BLOCK" if blocked else ("WARN" if warned else "PASS"),
            "counts": {"claims": len(claims), "block": blocked, "warn": warned},
            "items": [
                {"level": lv, "code": code, "id": cid, "msg": msg}
                for lv, code, cid, msg in r.items
            ],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"[写前三问] {a.manifest}  stage={a.stage}\n")
        for lv, code, cid, msg in r.items:
            tail = f" [{code}]" if code else ""
            print(f"[{lv:<5}] {cid:<4} {msg}{tail}")
        print(f"\n结论: {'不可交' if blocked else ('可交（有提醒）' if warned else '可交')}"
              f"  ({blocked} 阻断 / {warned} 提醒)")

    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
