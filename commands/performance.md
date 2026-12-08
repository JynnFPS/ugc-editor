---
description: See what performs - match posted Instagram reels to your edits and compare hooks, length, pace and music
argument-hint: [<Client>] [sync | report]
---

Performance for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

The database (`~/.ugc-editor/performance.db`) logs every export by itself; this command adds how each did.

1. **Accounts:** for each campaign asked about (all campaigns if none named), `$UGC perf accounts <Client>`
   (and `me` for their own accounts). If one has none, ask where those videos are posted (Instagram and/or TikTok
   @accounts, can be several) and save: `$UGC perf accounts <Client> instagram @a @b`,
   `$UGC perf accounts <Client> tiktok @c`. Skip campaigns they say aren't posted yet. Only Instagram and TikTok.
2. **Automatic or manual:** if `$UGC perf auto status` is off and they haven't chosen before, ask once:
   automatic daily sync (`$UGC perf auto daily 10:00`) or manual (this command / Sync now on the Analyze page).
3. **Sync:** `$UGC perf sync [<Client>]`. TikTok comes through yt-dlp (views, likes, comments, shares, saves; no
   sign-in). Instagram is read from each Reels tab with the editor's browser: views show signed out, but only the
   newest ~12 reels; if they post more than that between syncs, suggest `$UGC browser login https://www.instagram.com`
   once, where they sign in themselves.
4. **Report:** `$UGC perf report [<Client>] --json`, then tell them in plain words, short:
   - trial reels: which hook won each test and by how much;
   - what the top videos share (hook type, length, pace, music) vs the bottom ones;
   - 2-3 concrete changes for the next edits. For the full picture (charts, earnings) point them to /analyze. With fewer than ~8 matched videos, say it's early and only point
     out big gaps.
5. If they agree a lesson should stick ("always open with a callout for Ahaboard"), save it as in /remember
   (read `~/.claude/commands/remember.md`).
