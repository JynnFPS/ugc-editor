---
description: Set up or re-personalise the ugc-editor - checks the install, then asks about your campaigns and editing preferences
argument-hint: (no arguments)
---

Set up the ugc-editor for this person. Friendly and quick: a few questions at a time, sensible defaults, everything
skippable. Use AskUserQuestion when there are choices; ask in chat for free text (names, links). Launcher:
`UGC=~/.claude/skills/ugc-editor/bin/ugc`. The repo is the folder that link points into (`readlink ~/.claude/skills/ugc-editor`, then its parent).

1. **Check the install:** `$UGC doctor --json`.
   - Skill or slash-command links missing, or no Python env: run `<repo>/setup.sh`.
   - ffmpeg or uv missing: tell them to run `brew install ffmpeg uv` (ask before running it yourself).
   - If `~/.ugc-editor/settings.toml` already exists, show what's in it and ask what they want to change, instead of
     asking everything again.
Everything this writes is the person's own and stays on their computer (`~/.ugc-editor/`, their client folders).
Never write campaign names, client details or personal paths into the repo.

2. **Where the work lives:** where should their campaign folders go? Default `~/UGC` (or the current root if
   settings.toml has one). Make the folder if it's new.
3. **Campaigns (the questionnaire):** ask how many campaigns/clients they're running right now, then ask for each
   one's name. If that folder already has folders (doctor's clients / other folders), mention they can reuse those
   names. For each name:
   - new name: `$UGC client <Name>`.
   - existing folder: `$UGC client <Name>` only adds the missing empty subfolders (inbox/ raw/ ... ); ask first, and
     never move or rename their existing files.
4. **Per campaign** (one short round each, all optional; skip any they don't care about):
   - Reference reels to copy (Instagram reel links or an @account): offer to run /research for it now or later.
   - Brand or product names Whisper might mishear (e.g. a brand "Lumi" heard as "Lumee") -> `[words.replace]` in `<Client>/client.toml`.
   - A different caption height from the client's brief -> `[captions] center_y` in client.toml (must stay out of the red zone).
   - A music bed file -> `[audio] music` in client.toml.
   - Client rules in plain words (max length, never speed up, tone, CTA, things to avoid) -> `<Client>/client.md`.
     The editor reads client.md before every edit for that client.
5. **Your editing preferences** (defaults in brackets; only write what they change):
   - Words on screen per caption [2-3] -> `[captions] min_words / max_words`.
   - Caption height [y 1340, about 70% down] -> `[captions] center_y`.
   - How tight the cuts are [remove every pause of 0.15 s+] -> `[cuts] max_pause` (0.25 = a bit looser).
   - Speech language [English] -> `[words] language`.
   - Default music bed [none] -> `[audio] music`.
   Locked, don't offer to change: TikTok Sans Bold captions, the red zone.
6. **Today's Work folder:** /today puts every finished edit from today in one folder (default `~/Desktop/Today's Work`,
   `[today] folder` in settings.toml); yesterday's leave each time it runs. Ask where they want it.
7. **Analytics (optional):** their Instagram and TikTok @handles, their own (`$UGC perf accounts me instagram|tiktok @x`)
   and per campaign if those post elsewhere. Then ask: automatic daily sync (`$UGC perf auto daily 10:00`) or manual
   (/analyze or /performance when they want numbers). Nothing runs in the background unless they pick automatic.
8. **Optional sign-ins** (nothing needs them): Instagram, to research more than an account's first ~12 posts;
   Pinterest, to pull pins for picture-grid backgrounds. If they want one: `$UGC browser login <site>` opens a
   window where they sign in themselves. Never type or ask for their password.
9. **Write `~/.ugc-editor/settings.toml`**: `[folders] root = "..."` plus only the settings they changed, each
   with a short comment. Same key names as `<repo>/ugc-editor/rules.toml`. Then `$UGC doctor` again.
10. **Tour and finish.** Keep it short and friendly:
   - Their folder tree: the campaigns root and each campaign with its subfolders, one line saying what each is for
     (inbox = drop raw clips here; raw = talking clips, named by what's said; broll; assets; references; edits = one
     project per video; finished/<date> = exports). Show the Today's Work folder too.
   - The slash commands as a small table: /edit <Campaign>, /research <reel links> for <Campaign>, /new-client,
     /sort, /today, /setup (run again any time to change answers).
   - Their first edit, as 3 steps: drop clips in `<Campaign>/inbox/`, type `/edit <Campaign>`, find the export in
     `<Campaign>/finished/<today>/` and in Today's Work.
   - What was customised (only what they changed).
