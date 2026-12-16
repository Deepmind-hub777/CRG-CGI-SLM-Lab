#!/usr/bin/env python3
"""
Self-test suite for crg-audit-kit.

Every gate gets positive cases and adversarial cases. The adversarial cases are
the ones v1.0.0 got wrong; they are kept here so the fix cannot silently
regress.

Run:  python3 tests/run_all.py
Exit: 0 all pass, 1 any failure
"""

import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
RESULTS = []


def run(script, *args, cwd=None):
    proc = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, cwd=cwd,
    )
    return proc.returncode, proc.stdout, proc.stderr


def check(name, got, expected, extra_note=""):
    ok = got == expected
    RESULTS.append((ok, name, got, expected, extra_note))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: got {got}, expected {expected} {extra_note}".rstrip())


# Fixtures are assembled at runtime so that this file itself stays clean under G1.
FAKE_TOKEN = "ghp_" + "1234567890abcdefghij123456"
FAKE_TOKEN_ALT = "ghp_" + "abcdefghij1234567890XYZ"


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def main():
    node = shutil.which("node") or shutil.which("nodejs")
    print(f"node: {node or 'not found (JS compile checks will fall back)'}")

    with tempfile.TemporaryDirectory() as tmp:
        def p(name):
            return os.path.join(tmp, name)

        # ---------------------------------------------------------------- G1
        write(p("clean.txt"), "hello world, no credentials here")
        write(p("dirty.txt"), "token = " + FAKE_TOKEN)
        check("G1 clean text", run("gate_g1_secrets.py", p("clean.txt"))[0], 0)
        rc, out, _ = run("gate_g1_secrets.py", p("dirty.txt"))
        check("G1 token text blocks", rc, 2)
        check("G1 stdout leaks nothing", "ghp_" in out, False)
        check("G1 names the rule", "GITHUB_CLASSIC_PAT" in out, True)

        write(p("split.html"), "<html><body><p>" + FAKE_TOKEN[:4] + "<b>" + FAKE_TOKEN[4:24] + "</b>" + FAKE_TOKEN[24:] + "</p></body></html>")
        check("G1 token split by inline markup", run("gate_g1_secrets.py", p("split.html"))[0], 2)

        hidden = base64.b64encode(FAKE_TOKEN_ALT.encode()).decode()
        write(p("b64.html"), f"<html><body><p>Z2hw{hidden}</p></body></html>")
        check("G1 token inside base64 run", run("gate_g1_secrets.py", p("b64.html"))[0], 2)

        with zipfile.ZipFile(p("doc.docx"), "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            zf.writestr("word/document.xml", "<w:t>key " + FAKE_TOKEN + "</w:t>")
        check("G1 credential inside .docx", run("gate_g1_secrets.py", p("doc.docx"))[0], 2)

        big = "<html><body>" + ("x" * 200000) + "</body></html>"
        write(p("big_clean.html"), big)
        check("G1 large clean document", run("gate_g1_secrets.py", p("big_clean.html"))[0], 0)
        write(p("big_dirty.html"), big.replace("</body>", "<p>" + FAKE_TOKEN_ALT + "</p></body>"))
        check("G1 large document with token", run("gate_g1_secrets.py", p("big_dirty.html"))[0], 2)

        own = []
        for root_dir, _dirs, files in os.walk(ROOT):
            if ".git" in root_dir:
                continue
            for name in files:
                if name.endswith((".py", ".md", ".yml", ".yaml", ".html", ".csv", ".json")):
                    own.append(os.path.join(root_dir, name))
        check("G1 no false positive on the whole kit", run("gate_g1_secrets.py", *own)[0], 0)

        # -------------------------------------------------------- integrity
        write(p("valid.html"), "<html><body><script>const a = 1;</script></body></html>")
        check("integrity valid html", run("gate_integrity.py", p("valid.html"))[0], 0)

        write(p("cut_ellipsis.html"), "<html><body><script>const a = 'abc...")
        check("integrity ellipsis at EOF", run("gate_integrity.py", p("cut_ellipsis.html"))[0], 2)

        write(p("balanced_cut.html"), "<html><body><script>const a = 'abc</script></body></html>")
        check("integrity balanced tags, cut string", run("gate_integrity.py", p("balanced_cut.html"))[0], 2)

        write(p("cut_js.js"), "function f(){ if (x) { return 1;")
        check("integrity cut .js", run("gate_integrity.py", p("cut_js.js"))[0], 2)

        write(p("valid.js"), "function f(x){ return x + 1; }\nmodule.exports = f;\n")
        check("integrity valid .js", run("gate_integrity.py", p("valid.js"))[0], 0)

        write(p("cut.md"), "# Report\n\n```js\nconst a = 1;\n")
        check("integrity unclosed code fence in .md", run("gate_integrity.py", p("cut.md"))[0], 2)

        write(p("valid.md"), "# Report\n\n```js\nconst a = 1;\n```\n")
        check("integrity valid .md", run("gate_integrity.py", p("valid.md"))[0], 0)

        write(p("cut.csv"), "id,amount\n1,10\n2\n")
        check("integrity short csv row", run("gate_integrity.py", p("cut.csv"))[0], 2)

        write(p("valid.csv"), "id,amount\n1,10\n2,20\n")
        check("integrity valid csv", run("gate_integrity.py", p("valid.csv"))[0], 0)

        write(p("bad.json"), '{"a": 1, "b":')
        check("integrity invalid json", run("gate_integrity.py", p("bad.json"))[0], 2)

        write(p("bad.py"), "def f(:\n    pass\n")
        check("integrity invalid python", run("gate_integrity.py", p("bad.py"))[0], 2)

        # truncated embedded webp (declared length larger than payload)
        fake_webp = b"RIFF" + struct.pack("<I", 200) + b"WEBPVP8 " + b"\x00" * 40
        write(p("cut_image.html"), "<html><body><img src=\"data:image/webp;base64,"
              + base64.b64encode(fake_webp).decode() + "\"></body></html>")
        check("integrity truncated embedded image", run("gate_integrity.py", p("cut_image.html"))[0], 2)

        # baseline lock
        import hashlib
        digest = hashlib.sha256(open(p("valid.html"), "rb").read()).hexdigest()
        write(p("lock_short.json"), json.dumps({"valid.html": digest[0]}))
        check("lock refuses a 1-char prefix", run("gate_integrity.py", "--sha256-lock", p("lock_short.json"), cwd=tmp)[0], 1)
        write(p("lock_ok.json"), json.dumps({"valid.html": digest[:16]}))
        check("lock accepts a 16-char prefix", run("gate_integrity.py", "--sha256-lock", p("lock_ok.json"), cwd=tmp)[0], 0)
        write(p("lock_bad.json"), json.dumps({"valid.html": "0" * 16}))
        check("lock detects a changed file", run("gate_integrity.py", "--sha256-lock", p("lock_bad.json"), cwd=tmp)[0], 2)

        # ------------------------------------------------------- arithmetic
        check("ratio correct", run("gate_arithmetic.py", "ratio", "--num", "73550", "--den", "1728242",
                                   "--reported", "4.26", "--as-percent")[0], 0)
        check("ratio wrong", run("gate_arithmetic.py", "ratio", "--num", "10", "--den", "100",
                                 "--reported", "15", "--as-percent")[0], 2)

        write(p("gap.csv"), "id,amount\n1,10\n2,\n3,20\n")
        check("csv-sum refuses to skip blank cells", run("gate_arithmetic.py", "csv-sum", p("gap.csv"),
              "--col", "amount", "--expected", "30")[0], 2)
        check("csv-sum with --allow-empty", run("gate_arithmetic.py", "csv-sum", p("gap.csv"),
              "--col", "amount", "--expected", "30", "--allow-empty")[0], 0)

        write(p("parts.json"), json.dumps({"total": 30, "parts": {"a": 10, "b": 20, "meta": "x"}}))
        check("json-sum reconciles parts", run("gate_arithmetic.py", "json-sum", p("parts.json"),
              "--total-path", "total", "--parts-path", "parts", "--exclude", "meta")[0], 0)
        write(p("parts_bad.json"), json.dumps({"total": 40, "parts": {"a": 10, "b": 20}}))
        check("json-sum catches a wrong total", run("gate_arithmetic.py", "json-sum", p("parts_bad.json"),
              "--total-path", "total", "--parts-path", "parts")[0], 2)

        write(p("region.csv"), "id,attenders,pop\nA,73550,1728242\nB,173657,1728242\n")
        check("weighted aggregate (sum num / sum den)", run("gate_arithmetic.py", "agg", p("region.csv"),
              "--num-col", "attenders", "--den-col", "pop", "--expected", "7.15", "--as-percent")[0], 0)
        check("weighted aggregate catches a simple-mean mistake", run("gate_arithmetic.py", "agg", p("region.csv"),
              "--num-col", "attenders", "--den-col", "pop", "--expected", "4.26", "--as-percent")[0], 2)

        # ------------------------------------------------------- provenance
        base_html = ("<html><head><title>v0.4</title></head><body><script>\n"
                     "const alpha=1;\nconst beta=2;\nconst gamma=3;\n</script></body></html>")
        newer_html = ("<html><head><title>v0.4</title></head><body><script>\n"
                      "const alpha=1;\nconst beta=2;\nconst gamma=3;\nconst delta=4;\nconst epsilon=5;\n</script></body></html>")
        write(p("base.html"), base_html)
        write(p("older.html"), "<html><head><title>v0.4</title></head><body><script>\nconst alpha=1;\n</script></body></html>")
        write(p("newer.html"), newer_html)
        write(p("twin.html"), base_html)

        check("provenance fingerprint only", run("gate_provenance.py", p("base.html"))[0], 0)
        rc, out, _ = run("gate_provenance.py", p("older.html"), "--against", p("base.html"))
        check("provenance flags a superseded build", rc, 2)
        check("provenance names the verdict", "SUPERSEDED" in out, True)
        check("provenance detects identical build", run("gate_provenance.py", p("twin.html"), "--against", p("base.html"))[0], 0)
        check("provenance accepts an ahead build", run("gate_provenance.py", p("newer.html"), "--against", p("base.html"))[0], 0)
        check("provenance fails on missing expected version",
              run("gate_provenance.py", p("base.html"), "--expect-version", "0.5")[0], 2)
        check("provenance passes on present expected version",
              run("gate_provenance.py", p("base.html"), "--expect-version", "0.4")[0], 0)

        # --------------------------------------------- syntax vs truncation
        write(p("syntax.html"), "<html><body><script>const a = 1; const b = ;</script></body></html>")
        check("integrity JS syntax error still blocks", run("gate_integrity.py", p("syntax.html"))[0], 2)

        # ------------------------------------------------ composite runner
        examples = os.path.join(ROOT, "examples")
        rc, out, _ = run("run_all_gates.py", "--files", os.path.join(examples, "clean.html"),
                         "--arith", "ratio --num 16 --den 51258 --reported 0.03 --as-percent")
        check("runner: clean example", rc, 0)
        check("runner: unassigned baseline is recorded as skipped, not passed",
              '"G4_PROVENANCE"' in out and '"skipped"' in out, True)
        check("runner: truncated example blocks", run("run_all_gates.py", "--files",
              os.path.join(examples, "truncated.html"))[0], 2)
        check("runner: superseded example blocks", run("run_all_gates.py", "--files",
              os.path.join(examples, "provenance_older.html"), "--baseline",
              os.path.join(examples, "provenance_base.html"))[0], 2)
        check("runner: receipt carries the no-approval disclaimer", "does not mean approved" in out, True)

        # --------------------------------------------------------- regress
        # the exact v1.0.0 bug: a cut file with balanced tags must not pass
        check("regression: balanced-but-cut html", run("gate_integrity.py", p("balanced_cut.html"))[0], 2)
        check("regression: tag-split credential", run("gate_g1_secrets.py", p("split.html"))[0], 2)

    failed = [row for row in RESULTS if not row[0]]
    print()
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED:")
        for _, name, got, expected, note in failed:
            print(f"  - {name}: got {got}, expected {expected} {note}")
        return 1
    print("ALL_TESTS_PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
