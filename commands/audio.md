---
description: Music library - what's rising on TikTok right now, your own audio, and the best track for an edit
argument-hint: [rising | refresh | add <file or link> | list | pick <Client> [edit]]
---

Music library for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

- **refresh** (or any request here when the charts are over 2 days old: `refreshed` in
  `~/.ugc-editor/audio/library.json`): `$UGC audio trending` **in the background**. It snapshots TikTok's charts
  (Tokchart's free top 10s, worldwide and 6 countries, plus its genre charts) and gives every track a momentum:
  new, rising, steady or fading. Momentum compares snapshots, so it gets sharper the more often it runs (daily is
  best). Fading tracks are never picked. Spotify's US chart fills up to 200, marked "chart" (popular, not a TikTok
  trend). Audio comes from YouTube.
- **rising** (or nothing): `$UGC audio rising` and reply with the top 5-8 in a short list: song, rising or new,
  in how many charts. No wall of text.
- **add <file or link>**: `$UGC audio add <path or Instagram/YouTube link> [--name "Title - Artist"]`. Their own
  audio is never removed by a refresh.
- **list**: `$UGC audio list` (`--own`, `--trending`, `--find <text>`); summarise, don't paste 200 lines.
- **pick <Client> [edit]**: the newest edit if none named. `$UGC audio pick <project>` shows the top 5
  with why each is there (beats landing on the edit's cuts; rising/new/steady on TikTok and in how many charts; used
  in an outlier video in their niche, from /hooks; not used by that campaign in the last 3 weeks). Pick the
  first unless it clashes with the video's mood or client.md, then `$UGC audio pick <project> --apply` (or set
  `[audio] music` to the chosen file by hand), re-render, and check the music sits under the voice.
  Holiday songs are left out unless the video is seasonal: then add `--holiday`.

Note for them once: music burned into a post can get it muted or limited on Instagram/TikTok.
