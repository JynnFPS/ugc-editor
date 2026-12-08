---
description: Music library - refresh the 200 trending sounds, add your own audio, or pick the best track for an edit
argument-hint: [refresh | add <file or link> | list | pick <Client> [edit]]
---

Music library for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

- **refresh** (or nothing, and the library is over a week old): `$UGC audio trending` **in the background**
  (top TikTok songs/sounds from Tokchart's free charts, filled to 200 from the Spotify US daily chart; audio from
  YouTube). Tell them it takes a while the first time and runs on its own.
- **add <file or link>**: `$UGC audio add <path or Instagram/YouTube link> [--name "Title - Artist"]`. Their own
  audio is never removed by a refresh.
- **list**: `$UGC audio list` (`--own`, `--trending`, `--find <text>`); summarise, don't paste 200 lines.
- **pick <Client> [edit]**: the newest edit if none named. `$UGC audio pick <project>` shows the top 5
  (beats landing on the edit's cuts, how trending, not used by that campaign in the last 3 weeks). Pick the
  first unless it clashes with the video's mood or client.md, then `$UGC audio pick <project> --apply` (or set
  `[audio] music` to the chosen file by hand), re-render, and check the music sits under the voice.
  Holiday songs are left out unless the video is seasonal: then add `--holiday`.

Note for them once: music burned into a post can get it muted or limited on Instagram/TikTok.
