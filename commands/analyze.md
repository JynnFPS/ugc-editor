---
description: Open the Analyze page - your Instagram and TikTok stats, what's working, and base pay vs bonuses from a payment sheet
argument-hint: [payment sheet path] [summary]
---

Analyze for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. **Accounts:** `$UGC perf accounts me` (their own accounts) and, per campaign, `$UGC perf accounts <Client>`.
   If none are set, ask for their Instagram and TikTok @handles (their own, and any campaign-specific accounts)
   and save: `$UGC perf accounts me instagram @x`, `$UGC perf accounts me tiktok @y`
   (or `<Client>` instead of `me`). Only Instagram and TikTok.
2. **Automatic or manual (ask once, if `$UGC perf auto status` says off and they haven't chosen before):**
   automatic = numbers refresh every day by themselves (`$UGC perf auto daily 10:00`, a small macOS background job;
   off any time with `$UGC perf auto off` or the checkbox on the page); manual = nothing runs in the background,
   they press Sync now on the page or type /analyze or /performance. Do what they pick; never turn it on unasked.
3. **Payment sheet:** if they gave a path (CSV or .xlsx), copy it into `~/.ugc-editor/payments/`. They can also
   drop sheets on the page later.
4. Run `$UGC perf sync` (skip if it ran in the last hour), then `$UGC analyze` **in the background**; it opens the
   page in their browser (http://127.0.0.1:8766). Tell them what's on it: stats per platform, views per post,
   what's working (platform, hook type, length, pace, day and hour posted, campaign, music), trial winners,
   top and lowest posts, earnings (base vs bonus by month and campaign, per video, per 1,000 views).
5. **Summary** (or if they asked for one): `$UGC analyze --json` and give 3-5 plain findings with numbers, e.g.
   "TikTok gets 4x the median views of Instagram", "bonuses are 37% of earnings, mostly from Brightside",
   "videos under 20 s do best". With few posts, say it's early. If a sheet shows an error or odd columns, say which.
