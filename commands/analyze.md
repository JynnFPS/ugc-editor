---
description: Simple analytics in chat - views, typical views per post, engagement, top posts, which hooks won, which posts are still growing, saves/shares and comments, this week vs usual, best posting time (and earnings if you add a payment sheet)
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
3. **Edits made outside `ugc render`** (custom scripts) aren't logged, so posts can't show their hook. If a finished
   video from the last 2 weeks is missing from the exports table, log it first:
   `$UGC perf log <file.mp4> --client <Client> --hook "line 1 / line 2" --group <trial set> --music <track>`
   (read the hook off the video at 1 s if you don't know it).
4. `$UGC perf sync` (skip if `last_sync` below is under an hour old; it can take a few minutes, run it in the
   background), then `$UGC analyze --summary [--days N]`.
5. **Show one card** with the inline visual tool if this session has one (e.g. show_widget; load its guide first,
   silently). Instagram blue #257de0, TikTok orange #f47230, one-line legend only if both appear. In this order:
   - **4 number tiles:** Instagram views + posts, TikTok views + posts, typical views per post Instagram vs TikTok,
     this week vs usual (`vs_usual`: "3.8x" with "typical 5.9k vs 1.6k" under it; leave out a platform with no
     `vs_usual`). Add earned / bonus share tiles only if `earnings` is set.
   - **Hook leaderboard** (`trials`, newest first, at most 2 sets): per set a small horizontal bar chart, one bar per
     hook (hook text with " / " as spaces, the music under it if the set used more than one track), the winner bar
     solid and the rest at 40% opacity (an unsettled set: all bars at 40%, "too early" next to its name), each bar clickable to the post. If `trials` is empty, show `hooks` (top 5) as
     one bar chart instead; if both are empty, skip it.
   - **Growth** (`growth`, up to 5 posts that have 2+ points): one line chart, x = hours since posted (0-168),
     y = views, one line per post, labelled at its end; a post with `climbing: true` gets a solid line and "still
     climbing", the rest dashed and gray-ish. Skip if no post has 2 points.
   - **Engagement row** (small text tiles, only values that aren't null): engagement % Instagram vs TikTok, saves +
     shares per 1,000 views, comments per 1,000 views (comments ≈ people asking for the link when the CTA says
     "comment").
   - **Best time** (`timing`, only if a platform has 10+ posts): one line of text, best part of day and best weekday
     with their typical views and post counts ("evenings: 4.2k typical over 9 posts").
   Nothing else in the card. No tool for visuals: short markdown tables instead (top 5, then the trial set).
6. **Text: at most 4 short bullets**, each one plain finding with a number ("the POV hook beat the next one 3.6x",
   "the Dec 10 POV trial is still climbing: +20k in the last day", "Instagram gets about 10x the views per post").
   Name a trial winner only if the set is `settled` (every post 24 h+ old) and it beat the runner-up by 1.5x or more;
   an unsettled set is "too early: youngest post is N h old", a close one is "too close to call". For best
   time, say how few posts it's based on. No headings, no wall of text. If `unmatched` is over half the posts, add
   one line: those posts aren't linked to an edit, so their hooks can't be compared. If Instagram shows exactly 12
   reels, add one line: signed out it only sees the newest 12 (`$UGC browser login https://www.instagram.com` once,
   they sign in themselves, to see more).
