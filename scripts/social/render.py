#!/usr/bin/env python3
"""Render the 1080x1080 Instagram tiles of a social plan.

Usage: python3 scripts/social/render.py social/plans/<start>.json

Output: public/social/<assets_token>/<start>/<slug>.png
Requires Python Playwright with Chromium
(pip install playwright && playwright install chromium) and network access
to Google Fonts (Poppins, Lora).

Web fonts are loaded explicitly (document.fonts.load + document.fonts.ready)
before measuring, otherwise the auto-fit runs on fallback metrics and the
footer gets pushed down. Always inspect every PNG visually before the PR.
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TPL = os.path.join(ROOT, "scripts", "social", "templates", "tile.html")
CFG = json.load(open(os.path.join(ROOT, "social", "config.json"), encoding="utf-8"))

FIT = """async (d) => {
  document.getElementById('lemma').textContent = d.lemma;
  document.getElementById('def').textContent = d.short;
  const tags = document.getElementById('tags');
  for (const [cls, v] of [['pos', d.pos], ['dom', d.dom]]) {
    if (!v) continue;
    const s = document.createElement('span'); s.className = 'tag ' + cls; s.textContent = v; tags.appendChild(s);
  }
  await Promise.all(['700 150px Poppins', '700 36px Poppins', '600 32px Poppins', '500 26px Poppins',
    'italic 500 50px Lora'].map(f => document.fonts.load(f)));
  await document.fonts.ready;
  const wrap = document.getElementById('wrap'), foot = document.getElementById('foot');
  const L = document.getElementById('lemma'), D = document.getElementById('def');
  const fits = () => {
    const w = wrap.getBoundingClientRect(), fb = foot.getBoundingClientRect(), db = D.getBoundingClientRect();
    return fb.bottom <= w.bottom + 0.5 && db.bottom + 36 <= fb.top && L.scrollWidth <= L.clientWidth + 1;
  };
  let a = 150, b = 50;
  while (!fits() && a > 64) { a -= 4; L.style.fontSize = a + 'px'; }
  while (!fits() && b > 38) { b -= 2; D.style.fontSize = b + 'px'; }
  return {lemma: a, def: b, ok: fits()};
}"""


async def main(plan_path):
    plan = json.load(open(plan_path, encoding="utf-8"))
    out_dir = os.path.join(ROOT, "public", "social", CFG["assets_token"], plan["start"])
    os.makedirs(out_dir, exist_ok=True)
    bad = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for day in plan["days"]:
            pg = await browser.new_page(viewport={"width": 1080, "height": 1080})
            await pg.goto("file://" + TPL)
            await pg.wait_for_load_state("networkidle")
            res = await pg.evaluate(FIT, {"lemma": day["lemma"], "short": day["shortDefinition"],
                                          "pos": day["pos"], "dom": day["domain"]})
            await pg.screenshot(path=os.path.join(out_dir, f"{day['slug']}.png"))
            await pg.close()
            print(day["date"], day["slug"], res)
            if not res["ok"]:
                bad += 1
                print(f"WARNING {day['slug']}: text does not fit")
        await browser.close()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
