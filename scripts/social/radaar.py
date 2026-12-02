#!/usr/bin/env python3
"""Schedule the posts of a social plan in Radaar (official MCP server, JSON-RPC over HTTP).

Usage (the credential proxy injects the bearer token):
  pplx credentials run <radaar-handle> -- python3 scripts/social/radaar.py social/plans/<start>.json [--date YYYY-MM-DD] [--at "YYYY-MM-DD HH:MM:SS"]
  pplx credentials run <radaar-handle> -- python3 scripts/social/radaar.py --get <post_key>

For each selected day: create -> update (channel, caption) -> media upload (public URL) ->
schedule -> get (expects wr_process_status SCHEDULED, channel WAITING). The post key is
written back into the plan as radaar_post_key. Days that already have a key are skipped.
--at overrides publish_at (Rome local time) for a single --date (used for tests).
"""
import argparse
import json
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG = json.load(open(os.path.join(ROOT, "social", "config.json"), encoding="utf-8"))
WS = CFG["radaar"]["workspace_id"]
_id = 0


def call(tool, args):
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": "tools/call",
                       "params": {"name": tool, "arguments": args}}).encode()
    raw = subprocess.run(
        ["curl", "-s", "--max-time", "180", "https://mcp.radaar.io/", "-H", "Content-Type: application/json",
         "-H", "Accept: application/json, text/event-stream", "--data-binary", "@-"],
        input=body, capture_output=True, check=True).stdout.decode("utf-8")
    lines = [l[6:] for l in raw.splitlines() if l.startswith("data: ")] or [raw]
    msg = json.loads(lines[-1])
    if "error" in msg:
        raise RuntimeError(f"{tool}: {msg['error']}")
    res = msg["result"]
    txt = "".join(c.get("text", "") for c in res.get("content", []))
    if res.get("isError"):
        raise RuntimeError(f"{tool}: {txt}")
    try:
        return json.loads(txt)
    except ValueError:
        return txt


def find_key(obj):
    if isinstance(obj, dict):
        for k in ("key", "post_key"):
            if isinstance(obj.get(k), str):
                return obj[k]
        for v in obj.values():
            r = find_key(v)
            if r:
                return r
    return None


def schedule_day(day, publish_at):
    ctype = "SINGLE_IMAGE"
    created = call("publishing_scheduler_post_create",
                   {"workspace_id": WS, "publish_at": publish_at, "content_type": ctype})
    key = find_key(created)
    if not key:
        raise RuntimeError(f"no post key in create response: {created}")
    variations, keys = {}, []
    for ch in day["channels"]:
        keys.append(CFG["radaar"]["channels"][ch])
        variations[ch] = {"title": None, "caption": day["captions"][ch]}
    first = day["channels"][0]
    call("publishing_scheduler_post_update", {
        "workspace_id": WS, "post_key": key, "channels_keys": keys, "content_type": ctype,
        "content_caption": day["captions"][first], "content_variations": variations})
    call("publishing_scheduler_post_media_file_upload", {
        "workspace_id": WS, "post_key": key, "group_type": ctype,
        "urls": day["media"], "alt_texts": day["alt_texts"]})
    call("publishing_scheduler_post_schedule", {"workspace_id": WS, "post_key": key})
    got = call("publishing_scheduler_post_get", {"workspace_id": WS, "post_key": key})
    return key, got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", nargs="?")
    ap.add_argument("--date")
    ap.add_argument("--at")
    ap.add_argument("--get")
    a = ap.parse_args()
    if a.get:
        print(json.dumps(call("publishing_scheduler_post_get", {"workspace_id": WS, "post_key": a.get}),
                         ensure_ascii=False, indent=2))
        return
    plan = json.load(open(a.plan, encoding="utf-8"))
    for day in plan["days"]:
        if a.date and day["date"] != a.date:
            continue
        if day.get("radaar_post_key"):
            print(day["date"], "already scheduled", day["radaar_post_key"])
            continue
        publish_at = a.at if (a.at and a.date) else f"{day['date']} {day['time']}:00"
        key, got = schedule_day(day, publish_at)
        day["radaar_post_key"] = key
        day["publish_at"] = publish_at
        with open(a.plan, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(day["date"], day["slug"], key, publish_at)
        print(json.dumps(got, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    sys.exit(main())
