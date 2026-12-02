# Social pipeline — "Una parola al giorno dal Paroliere"

## Schedule (Europe/Rome)
- Every day at 11:00, Saturday and Sunday included: one lemma, one 1080×1080 tile + caption.
- No carousel, no weekly recap.

## Channel
| Channel | Tool | Notes |
|---|---|---|
| Instagram professional "Fabrizio Gabrielli" | Radaar (`INSTAGRAM_COM_PROFESSIONAL`, key `565b4fcb55ffd936729d0a9f191358bc`) | "link in bio" → https://ilparoliere.online |
| Facebook personal profile | none (manual, by the user) | Meta does not allow third-party publishing to personal profiles. Test 2026-12-02: with Instagram auto-share to Facebook enabled, the post published through Radaar was **not** reshared. Decision: Instagram only; any Facebook reshare is manual. No workarounds. |

No Pistakkio® brand channels (pages, LinkedIn, GBP, Telegram).

## Files
- `social/config.json`: site, asset token, time, hashtags, limits, Radaar workspace and channel.
- `social/log.json`: every planned/published lemma (`date`, `slug`, `domain`, `class`, `plan`). Source of truth for rotation.
- `social/plans/<start>.json`: one plan per week (Saturday → Friday) or partial week, with caption, media URL, alt text and `radaar_post_key`.
- `scripts/social/export-lemmas.ts`: dumps the file-based lemma seed source (`src/content/lemmas/static.ts`) as JSON.
- `scripts/social/plan.py`: selects the lemmas and writes plan + log.
- `scripts/social/render.py` + `templates/tile.html`: renders the tiles into `public/social/<token>/<start>/<slug>.png`.

`/social/*` is served with `X-Robots-Tag: noindex, noimageindex`; the random token keeps the
folder non-guessable. Not in sitemap or robots.txt. Files under `public/` do not trigger the
DB migrate/seed workflow.

## Data used (never rewritten for social)
- Tile: `lemma`, `partOfSpeech` (+ `gender` when not already included), first `domains` item, `shortDefinition`.
- Caption: `lemma`, grammatical label, `definition`.

## Selection rules
1. Lemmas not yet in `social/log.json`.
2. `shortDefinition` ≤ 140 characters and no banned word ("eppure") in `definition`/`shortDefinition`. Excluded lemmas are listed by the planner, never rewritten.
3. Public page `/parola/<slug>` answers 200 with real HTML (`<h1>`), whatever the editorial status.
4. Never the same first domain on two consecutive days (hard rule, log included).
5. Prefer a different grammatical class from the previous day (soft rule: nouns are ~75% of the corpus).
6. Deterministic shuffle seeded with the plan start date.

## Caption
```
Una parola al giorno dal Paroliere

📖 <lemma> (<grammatical label>)

<definition>

La voce completa su ilparoliere.online: link in bio.

#ilparoliere #ilparoliereonline #linguaitaliana #paroleitaliane #italiano #dizionario #unaparolaalgiorno
```
No URLs with UTM parameters, no short links. Max 2200 characters (Instagram limit).

## Weekly cycle
1. **Friday 10:30** — the agent runs `plan.py` for the week starting the next day (Saturday → Friday), runs `render.py`, inspects every PNG visually, opens a PR `social/plan-<start>` and asks for approval.
2. **On "sì"** — merge (`--no-ff`), verify every media URL on production (200 + `x-robots-tag: noindex, noimageindex`; PR deploy previews have no DB and Radaar cannot read password-protected or preview URLs), then for each day in Radaar:
   1. `publishing_scheduler_post_create` `{workspace_id, publish_at: "YYYY-MM-DD 11:00:00", content_type: "SINGLE_IMAGE"}`
   2. `publishing_scheduler_post_update` `{channels_keys, content_type, content_caption, content_variations: {"INSTAGRAM_COM_PROFESSIONAL": {"title": null, "caption": ...}}}`
   3. `publishing_scheduler_post_media_file_upload` `{group_type: "SINGLE_IMAGE", urls: [...], alt_texts: [...]}`
   4. `publishing_scheduler_post_schedule`
   5. `publishing_scheduler_post_get`: `wr_process_status` = `SCHEDULED`, channel `WAITING`.

   `scripts/social/radaar.py` runs steps 1–5 for every day without a key and writes
   `radaar_post_key` and `publish_at` back into the plan:
   `pplx credentials run <radaar-handle> -- python3 scripts/social/radaar.py social/plans/<start>.json`
   (check one post: `... radaar.py --get <post_key>`). Then record the keys through a small PR.

Full automation (no Friday approval) starts only on the user's explicit decision.

## Bootstrap
- Test 2026-12-02 10:30 (acredine): published on Instagram (https://www.instagram.com/p/DgcPI_LDL-E/), not reshared to Facebook.
- First plan: Monday 2026-12-07 → Friday 2026-12-11, all five posts scheduled on 2026-12-02.
- Plan 2026-12-12 → 2026-12-18 approved and scheduled on 2026-12-02; the Friday automation starts on 2026-12-18 (plan 2026-12-19 → 2026-12-25).
- First automated plan: Saturday 2026-12-19 → Friday 2026-12-25, prepared Friday 2026-12-18.

## Local run
```bash
npm ci
pip install playwright && playwright install chromium
python3 scripts/social/plan.py --start 2026-12-07 --end 2026-12-11   # or no flag: next Saturday → Friday
python3 scripts/social/render.py social/plans/2026-12-07.json
```

## Housekeeping
Radaar keeps its own copy of each image. Image folders older than four weeks can be removed from `public/social/` with a cleanup PR.
