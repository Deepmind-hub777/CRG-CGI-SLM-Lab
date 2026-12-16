#!/usr/bin/env python3
"""
render_probe.py — browser-rendered evidence producer for the CRG rule engine.

Static regex cannot prove a runtime-filled slot (tr(...), fetch) or the default
first screen of a JS-driven SPA. This script opens the target offline file in
Chromium with NO hash, waits for render, and emits a JSON receipt that
gate_rules.py --rendered-report can verify:

  - target_sha256 (freshness against the live file)
  - hash (must be empty: the default screen is opened without a hash)
  - slots: rendered text of the identity slots (#brand / #title / #foot / document.title)
  - rendered_signals: global tab/reading, active nav, visible panels
  - screenshots for the human visual review (mobile + desktop)
  - timing / image payload for the performance blind spot

The probe only collects facts. It does NOT decide release; gate_rules.py applies
the baseline in rules.yaml and the human signs off.

Exit codes: 0 ok, 1 usage/environment error, 2 render failed.
"""

import argparse
import hashlib
import json
import os
import sys
import datetime

DEFAULT_CHROMIUM = "/usr/local/bin/chromium"

COLLECT_JS = r"""
() => {
  const txt = (sel) => {
    const e = document.querySelector(sel);
    return e ? (e.innerText || "").trim().slice(0, 200) : null;
  };
  let tab = null, reading = null;
  try { if (typeof tab !== "undefined") tab = tab; } catch (e) {}
  try { if (typeof reading !== "undefined") reading = reading; } catch (e) {}
  const navs = Array.from(document.querySelectorAll("#tabs button, nav button, [data-tab], .tab"));
  const activeNav = navs
    .filter((b) => {
      const cls = (b.className && b.className.toString()) || "";
      // class token boundary: "on" must not match "icon"; aria-current/selected also count.
      if (/(^|\s)(active|selected|current|on)(\s|$)/i.test(cls)) return true;
      return b.getAttribute("aria-current") === "true" || b.getAttribute("aria-selected") === "true";
    })
    .map((b) => (b.innerText || "").trim())
    .filter(Boolean)
    .slice(0, 6);
  const panels = Array.from(document.querySelectorAll("main section, main article, main > div, [id^='view'], [id^='panel']"))
    .filter((e) => {
      const r = e.getBoundingClientRect();
      const st = getComputedStyle(e);
      return r.width > 80 && r.height > 80 && st.display !== "none" && st.visibility !== "hidden";
    })
    .map((e) => ({
      id: e.id || null,
      cls: (e.className && e.className.toString().slice(0, 60)) || null,
      tag: e.tagName.toLowerCase(),
      head: (e.innerText || "").trim().slice(0, 80),
    }))
    .slice(0, 10);
  return {
    hash: location.hash,
    tab,
    reading,
    slots: {
      brand: txt("#brand"),
      title: txt("#title"),
      foot: txt("#foot"),
      document_title: document.title,
    },
    activeNav,
    panels,
    bodyHead: (document.body.innerText || "").replace(/\s+/g, " ").slice(0, 400),
  };
}
"""

TIMING_JS = r"""
() => {
  const res = performance.getEntriesByType("resource");
  const imgs = res.filter((r) => r.initiatorType === "img" || /^data:image/.test(r.name));
  const nav = performance.timing || {};
  return {
    load_ms: nav.loadEventEnd - nav.navigationStart,
    dom_content_loaded_ms: nav.domContentLoadedEventEnd - nav.navigationStart,
    resources: res.length,
    resource_images: imgs.length,
    image_bytes: imgs.reduce((a, r) => a + (r.encodedBodySize || r.transferSize || 0), 0),
    dom_images: document.images.length,
  };
}
"""


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_viewport(browser, target_url, name, width, height, mobile, wait_ms, shots_dir):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2,
        is_mobile=mobile,
        has_touch=mobile,
    )
    page = context.new_page()
    page.goto(target_url, wait_until="load", timeout=60000)
    page.wait_for_timeout(wait_ms)
    facts = page.evaluate(COLLECT_JS)
    timing = page.evaluate(TIMING_JS)
    shot_path = None
    if shots_dir:
        os.makedirs(shots_dir, exist_ok=True)
        shot_path = os.path.join(shots_dir, f"{name}_top.png")
        page.screenshot(path=shot_path, full_page=False)
    context.close()
    return {"name": name, "width": width, "height": height, "mobile": mobile,
            "facts": facts, "timing": timing, "screenshot": shot_path}


def main():
    parser = argparse.ArgumentParser(description="Browser-rendered receipt producer for gate_rules")
    parser.add_argument("--target", required=True)
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--shots-dir", default=None)
    parser.add_argument("--wait-ms", type=int, default=2500)
    parser.add_argument("--chromium", default=DEFAULT_CHROMIUM)
    parser.add_argument("--viewports", default="both", choices=["mobile", "desktop", "both"])
    args = parser.parse_args()

    if not os.path.isfile(args.target):
        print(json.dumps({"gate": "RENDER_PROBE", "status": "ERROR",
                          "error": f"target not found: {args.target}"}, ensure_ascii=False))
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"gate": "RENDER_PROBE", "status": "ERROR",
                          "error": f"playwright unavailable: {exc}"}, ensure_ascii=False))
        return 1

    target_url = "file://" + os.path.abspath(args.target)
    viewports = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=args.chromium,
                                        args=["--no-sandbox", "--allow-file-access-from-files"])
            if args.viewports in ("mobile", "both"):
                viewports.append(probe_viewport(browser, target_url, "mobile", 390, 844, True,
                                                args.wait_ms, args.shots_dir))
            if args.viewports in ("desktop", "both"):
                viewports.append(probe_viewport(browser, target_url, "desktop", 1440, 900, False,
                                                args.wait_ms, args.shots_dir))
            browser.close()
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"gate": "RENDER_PROBE", "status": "ERROR", "error": str(exc)},
                         ensure_ascii=False))
        return 2

    primary = viewports[0]["facts"]
    receipt = {
        "gate": "RENDER_PROBE",
        "status": "OK",
        "target": args.target,
        "target_sha256": sha256_of(args.target),
        "rendered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "chromium": args.chromium,
        "wait_ms": args.wait_ms,
        # Top-level fields consumed by gate_rules.py --rendered-report.
        "hash": primary.get("hash", ""),
        "slots": primary.get("slots", {}),
        "rendered_signals": {
            "tab": primary.get("tab"),
            "reading": primary.get("reading"),
            "activeNav": primary.get("activeNav", []),
            "panels": primary.get("panels", []),
        },
        "bodyHead": primary.get("bodyHead", ""),
        "viewports": viewports,
        "note": "facts only; gate_rules applies the baseline and the human signs off",
    }
    with open(args.json_out, "w", encoding="utf-8") as handle:
        json.dump(receipt, handle, ensure_ascii=False, indent=2)
    print(json.dumps({"gate": "RENDER_PROBE", "status": "OK",
                      "target_sha256": receipt["target_sha256"][:16],
                      "hash": receipt["hash"], "tab": primary.get("tab"),
                      "reading": primary.get("reading"),
                      "slots": primary.get("slots"),
                      "shots": [v["screenshot"] for v in viewports if v["screenshot"]]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
