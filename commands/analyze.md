---
description: Simple analytics in chat - your Instagram and TikTok views, typical views per post, engagement, top posts (and earnings if you add a payment sheet)
argument-hint: [days, default 30] [payment sheet path]
---

Analytics for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.
Keep it simple and inside this chat: never open a browser page or a localhost link (only if they ask for "the full page":
then `$UGC analyze` in the background).

1. **Accounts:** `$UGC perf accounts me`. If none, ask for their Instagram and TikTok @handles (links are fine) and save:
   `$UGC perf accounts me instagram @x`, `$UGC perf accounts me tiktok @y`. Only Instagram and TikTok.
   Ask once, if `$UGC perf auto status` is off and they haven't chosen: sync automatically every day, or only when
   they ask? Automatic = `$UGC perf auto daily 10:00`. Never turn it on unasked.
2. **Payment sheet** (if they gave a CSV/.xlsx path): copy it into `~/.ugc-editor/payments/`.
3. `$UGC perf sync` (skip if `last_sync` below is under an hour old), then `$UGC analyze --summary [--days N]`.
4. **Show one small card** with the inline visual tool if this session has one (e.g. show_widget; load its guide
   first, silently): 4 number tiles (Instagram views + posts, TikTok views + posts, typical views per post
   Instagram vs TikTok, engagement Instagram vs TikTok; add earned / bonus share tiles only if `earnings` is set) and one
   horizontal bar chart of the top 5 posts (clickable to the post, Instagram blue #257de0, TikTok orange #f47230,
   one-line legend only if both appear). Nothing else in the card. No tool for visuals: a 5-line markdown table instead.
5. **Text: at most 3 short bullets**, each one plain finding with a number ("Instagram gets about 4x the views per
   post", "your best posts open by naming the audience"). No headings, no wall of text. If Instagram shows exactly
   12 reels, add one line: signed out it only sees the newest 12 (`$UGC browser login https://www.instagram.com`
   once, they sign in themselves, to see more).
