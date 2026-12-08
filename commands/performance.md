---
description: See what performs - match posted Instagram reels to your edits and compare hooks, length, pace and music
argument-hint: [<Client>] [sync | report]
---

Performance for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

The database (`~/.ugc-editor/performance.db`) logs every export by itself; this command adds how each did.

1. **Accounts:** for each campaign asked about (all campaigns if none named), `$UGC perf accounts <Client>`.
   If one has none, ask where that campaign's videos are posted (Instagram @accounts, can be several) and save:
   `$UGC perf accounts <Client> @acct1 @acct2`. Skip campaigns they say aren't posted yet.
2. **Sync:** `$UGC perf sync [<Client>]` (reads each account's Reels tab with the editor's browser; views show
   signed out, but only the newest ~12 reels. If they post more than that between syncs, suggest
   `$UGC browser login https://www.instagram.com` once, where they sign in themselves).
3. **Report:** `$UGC perf report [<Client>] --json`, then tell them in plain words, short:
   - trial reels: which hook won each test and by how much;
   - what the top videos share (hook type, length, pace, music) vs the bottom ones;
   - 2-3 concrete changes for the next edits. With fewer than ~8 matched videos, say it's early and only point
     out big gaps.
4. If they agree a lesson should stick ("always open with a callout for Ahaboard"), save it as in /remember
   (read `~/.claude/commands/remember.md`).
