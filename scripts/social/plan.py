#!/usr/bin/env python3
"""Plan the daily Instagram posts of Il Paroliere ("Una parola al giorno").

Usage:
  python3 scripts/social/plan.py                                  # next Saturday -> Friday
  python3 scripts/social/plan.py --start 2026-12-07 --end 2026-12-11   # partial week (bootstrap)
  python3 scripts/social/plan.py --dry-run

One post per day at 11:00 Europe/Rome, Saturday and Sunday included.
Single channel: Instagram professional profile "Fabrizio Gabrielli" (Radaar).

Selection rules:
  1. lemmas not yet in social/log.json;
  2. shortDefinition <= max_short_definition chars and no banned word in the
     definition or shortDefinition (excluded lemmas are listed, never rewritten);
  3. the public page /parola/<slug> answers 200 with real HTML (<h1>);
  4. never the same first domain on two consecutive days (hard rule, log included);
  5. prefer a different grammatical class from the previous day (soft rule:
     nouns are ~75% of the corpus, so this cannot be a hard constraint);
  6. deterministic: shuffling is seeded with the plan start date.

Writes social/plans/<start>.json and appends the planned lemmas to
social/log.json. Rendering is a separate step (render.py).
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOCIAL = os.path.join(ROOT, "social")
CFG = json.load(open(os.path.join(SOCIAL, "config.json"), encoding="utf-8"))
SATURDAY, FRIDAY = 5, 4
CHANNEL = "INSTAGRAM_COM_PROFESSIONAL"


def load_lemmas():
    out = subprocess.run(
        ["npx", "--no-install", "tsx", os.path.join("scripts", "social", "export-lemmas.ts")],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def pos_class(pos):
    """Coarse grammatical class: sostantivo, aggettivo, verbo, locuzione, sigla..."""
    first = re.split(r"[\s,;/_-]+", (pos or "").strip().lower())[0]
    return {"nome": "sostantivo"}.get(first, first)


def first_domain(l):
    return (l.get("domains") or [""])[0]


def pos_label(l):
    pos, g = l.get("partOfSpeech") or "", l.get("gender") or ""
    return f"{pos} {g}".strip() if g and g not in pos else pos


def lemma_url(slug):
    return CFG["site"] + CFG["lemma_path"].format(slug=slug)


def is_live(slug):
    try:
        req = urllib.request.Request(lemma_url(slug), headers={"User-Agent": "ilparoliere-social-planner"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200 and "<h1" in r.read().decode("utf-8", "replace")
    except Exception:
        return False


def eligible(l):
    text = f"{l['definition']} {l['shortDefinition']}".lower()
    if len(l["shortDefinition"]) > CFG["max_short_definition"]:
        return "shortDefinition > %d" % CFG["max_short_definition"]
    for w in CFG["banned_words"]:
        if re.search(r"\b%s\b" % re.escape(w), text):
            return f"banned word: {w}"
    return ""


def caption(l):
    return (
        f"{CFG['intro']}\n\n"
        f"📖 {l['lemma']} ({pos_label(l)})\n\n"
        f"{l['definition'].strip()}\n\n"
        f"La voce completa su ilparoliere.online: link in bio.\n\n"
        f"{CFG['hashtags']}"
    )


def asset_url(start, slug):
    return f"{CFG['site']}/social/{CFG['assets_token']}/{start}/{slug}.png"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="YYYY-MM-DD; default: next Saturday")
    ap.add_argument("--end", help="YYYY-MM-DD; default: first Friday on/after start")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    today = dt.date.today()
    start = dt.date.fromisoformat(a.start) if a.start else today + dt.timedelta(days=(SATURDAY - today.weekday()) % 7 or 7)
    end = dt.date.fromisoformat(a.end) if a.end else start + dt.timedelta(days=(FRIDAY - start.weekday()) % 7)
    if end < start:
        sys.exit("end before start")
    plan_path = os.path.join(SOCIAL, "plans", f"{start}.json")
    if os.path.exists(plan_path) and not a.dry_run:
        sys.exit(f"plan exists: {plan_path}")

    lemmas = load_lemmas()
    log_path = os.path.join(SOCIAL, "log.json")
    log = json.load(open(log_path, encoding="utf-8"))
    used = {r["slug"] for r in log}

    excluded = {}
    pool = []
    for l in lemmas:
        if l["slug"] in used:
            continue
        why = eligible(l)
        if why:
            excluded[l["slug"]] = why
        else:
            pool.append(l)
    rng = random.Random(str(start))
    pool.sort(key=lambda l: l["slug"])  # stable base order before the seeded shuffle
    rng.shuffle(pool)

    prev_dom = log[-1]["domain"] if log else None
    prev_cls = log[-1]["class"] if log else None
    days, new_log = [], []
    d = start
    while d <= end:
        pick = None
        for strict_cls in (True, False):
            for l in list(pool):
                if first_domain(l) == prev_dom or (strict_cls and pos_class(l["partOfSpeech"]) == prev_cls):
                    continue
                if not is_live(l["slug"]):
                    excluded[l["slug"]] = "page not live"
                    pool.remove(l)
                    continue
                pick = l
                break
            if pick:
                break
        if pick is None:
            sys.exit("no candidate left")
        pool.remove(pick)
        prev_dom, prev_cls = first_domain(pick), pos_class(pick["partOfSpeech"])
        cap = caption(pick)
        if len(cap) > CFG["max_caption"]:
            sys.exit(f"caption too long for {pick['slug']} ({len(cap)})")
        new_log.append({"date": d.isoformat(), "slug": pick["slug"], "domain": prev_dom,
                        "class": prev_cls, "plan": str(start)})
        days.append({
            "date": d.isoformat(), "time": CFG["daily_time"], "type": "single",
            "slug": pick["slug"], "lemma": pick["lemma"], "pos": pos_label(pick),
            "domain": prev_dom, "shortDefinition": pick["shortDefinition"],
            "url": lemma_url(pick["slug"]),
            "media": [asset_url(start, pick["slug"])],
            "alt_texts": [f"Il Paroliere, una parola al giorno: {pick['lemma']}. {pick['shortDefinition']}"],
            "channels": [CHANNEL],
            "captions": {CHANNEL: cap},
            "radaar_post_key": None,
        })
        d += dt.timedelta(days=1)

    plan = {"start": str(start), "end": str(end), "status": "planned", "days": days}
    if excluded:
        print("excluded (not rewritten):", json.dumps(excluded, ensure_ascii=False), file=sys.stderr)
    if a.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    os.makedirs(os.path.dirname(plan_path), exist_ok=True)
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log + new_log, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(plan_path)


if __name__ == "__main__":
    main()
