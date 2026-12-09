# ugc-editor: a Claude Code skill for editing UGC videos

Drop raw clips in a client's inbox and tell Claude "edit these". One editor for every UGC campaign, in place of the per-campaign copies of `cut.py`, `align.py` and `render.py`.
House rules live in [ugc-editor/rules.toml](ugc-editor/rules.toml); a project's `project.toml` overrides only what differs for that
campaign or client.

## Get started

In Claude Code, in any folder, say:

> Download https://github.com/JynnFPS/ugc-editor to ~/ugc-editor and set it up

or clone it yourself and open Claude Code in that folder. Claude welcomes you, installs it (`setup.sh`), asks a few
questions (where your campaign folders go, how many campaigns and their names, your caption and cut preferences)
and shows you around. Needs a Mac with Homebrew; Claude tells you if `ffmpeg` or `uv` is missing.

## Layout

```
editor/                     this repo
  README.md
  CLAUDE.md                 first-run welcome: Claude reads it when opened in this folder
  pyproject.toml, uv.lock   Python env (.venv, made by `uv sync`)
  setup.sh                  install: Python env + links into ~/.claude (then /setup in Claude Code)
  commands/                 slash commands: /setup /edit /sort /trial /hooks /audio /analyze /performance /research /new-client /today /review /remember /deliver /brief /cleanup (linked into ~/.claude/commands)
  ugc-editor/               the skill (linked into ~/.claude/skills/ugc-editor)
    SKILL.md                what Claude reads: when to use it, workflow, rules, QA
    rules.toml              house rules (red zone, captions, cuts, audio)
    requirements.txt
    bin/ugc                 the launcher
    scripts/ugc/            the code
    assets/                 red-zone mask + guide, TikTok Sans
  test/                     test projects (not part of the skill)
```

## Install (any Mac)

Needs Homebrew `ffmpeg` and `uv` (`brew install ffmpeg uv`).

```bash
git clone https://github.com/JynnFPS/ugc-editor.git ~/ugc-editor
~/ugc-editor/setup.sh
```

`setup.sh` makes the Python env and links the skill and the slash commands into `~/.claude/`. It can be run again any time.
Then open Claude Code and type **`/setup`**: it checks the install and asks where your client folders live, how many
campaigns you run and their names (making a folder for each), per-campaign details (reference reels, brand names Whisper
mishears, caption height, music, client rules) and your editing preferences (words per caption, caption height, how tight
the cuts are). Your answers go in `~/.ugc-editor/settings.toml`, `<Client>/client.toml` and `<Client>/client.md`, not
in the repo, so `git pull` never overwrites them and nobody gets anyone else's campaigns. Campaign folders
go wherever you pick (default `~/UGC/<Campaign>/`). `ugc doctor` shows what's installed. No account sign-in is needed;
signing the editor's browser in to Instagram or Pinterest (you type your password yourself) only adds more research posts
and pin images.

Run it yourself with `~/.claude/skills/ugc-editor/bin/ugc` (works from any folder), or in Claude
Code just say "edit these", "sort my clips", "download this reel".

## Slash commands (in Claude Code)

| Command | Does |
|---|---|
| `/research <Instagram reel links, or @account> [for <Client>]` | pulls those reels (or the account's recent ones), measures length, cut pace, words/s, hooks and caption look, and writes `style.md`: how to copy their editing |
| `/new-client <Name> [reel links or @account]` | makes the client folder, and researches who to copy |
| `/edit <Client>` | sorts the inbox and edits every new raw clip, using the client's `style.md` |
| `/sort <Client>` | names and files the inbox only |
| `/trial <Client> [edit]` | trial reels: writes 3-5 hooks in different angles and exports the edit once per hook |
| `/hooks [<niche or Client>] [@creators]` | proven hooks: reads the hooks of videos that got 2x+ their creator's normal views (paid posts left out) and of their flops, types them (callout, question, open loop …) and compares each type with your own posts, per platform. /trial builds its hooks from this bank |
| `/analyze [days] [payment sheet]` | simple analytics right in the chat: Instagram and TikTok views, typical views per post, engagement, top 5 posts, and base pay vs bonuses if you add a payment sheet (CSV or Excel). `ugc analyze` opens a fuller page if you ever want one |
| `/performance [<Client>]` | matches your posted Instagram and TikTok videos to the edits and says what wins: trial hooks, hook type, length, pace, music |
| `/audio [rising \| refresh \| add <file or link> \| pick <Client>]` | music library: TikTok chart songs with their momentum (new, rising, steady, fading: from daily chart snapshots across 7 markets), your own audio, and a picker that takes rising songs whose beats land on the edit's cuts (fading ones never) |
| `/today` | puts today's finished edits from every campaign in the Desktop's Today's Work folder |
| `/review` | a page with today's edits from every campaign: play, approve, leave notes; then the notes get acted on |
| `/remember <rule> [for <Client>]` | saves a lasting preference so every future edit follows it |
| `/deliver <Client>` | uploads finished edits to the client's Google Drive folder (asks first) |
| `/brief <Client>` | turns a client brief (PDF, doc, message) into that campaign's rules and settings |
| `/cleanup` | shows what fills the disk and frees space by deleting only files the editor can rebuild |
| `/setup` | checks the install and personalises it: campaigns, client rules, your editing preferences |

Analytics sync either runs by itself every day (`ugc perf auto daily`, your choice in /setup or /analyze) or only
when you ask (/analyze, /performance). Your stats, payment sheets and music library stay in `~/.ugc-editor/`.

Check an install any time with `ugc selftest`: it makes a talking test clip (macOS voice), edits it and checks
every rule (pauses, retakes, lip sync, loudness, words, captions, red zone, font, emoji) in about 30 seconds.

The command files are in [commands/](commands/). Client-wide settings go in `<Client>/client.toml` (same keys as
rules.toml); a project's `project.toml` still overrides that.

## Folders: one layout for every client

```
<Client>/
  inbox/        drop new uploads here, any names
  raw/          talking clips, named by what's said:  2026-11-24_10-out-of-10-trips-to-take.mov
  broll/        no talking: screen-recording_10s / greenscreen_38s / broll_10s
  assets/       logos, app demos, screenshots (images from the inbox land here)
  references/   reference reels (ugc ref <url> --client <Client>), research/<creator>/ and style.md (/research)
  client.toml   optional: this client's settings (rules.toml keys)
  client.md     optional: this client's rules in plain words (length, tone, CTA, don'ts)
  edits/        one project per video
  finished/     exports by date:  finished/2026-12-05/<name>.mp4
```

```
ugc client Acme                         # make the folders
ugc sort Acme [--dry-run]               # name + file everything in Acme/inbox   (ugc sort Acme --undo)
ugc new Acme/raw/2026-11-24_how-i-quit-my-9-5.mov   # project in Acme/edits/<clip name>
ugc all Acme/edits/2026-11-24_how-i-quit-my-9-5     # ... -> Acme/finished/<today>/
```

Clip names: the filming date (the clip's own creation time), then the first real sentence (filler like "so",
"okay", "hi guys" dropped), up to 7 words. Retakes with the same hook get -2, -3; exact duplicates stay in the
inbox. Clips with no speech go to broll/ and are named by what they look like plus their length.

Or one stage at a time (each reads the previous stage's files, so any stage can be re-run):

| Stage | Command | Writes |
|---|---|---|
| Ingest | `ugc ingest P` | `work/src30.mov` (constant 30 fps, 1080x1920, gap-filled audio), `work/env.npy` (10 ms loudness) |
| Words | `ugc words P` | `work/words.json` (WhisperX: transcribe + wav2vec2 alignment, or align `script.txt`), `edit.txt` |
| Cut | `ugc cut P` | `work/clips.json`, `work/cut.mov` |
| Captions | `ugc captions P` | `work/captions.json` + images; checks the red zone, renders nothing |
| Render | `ugc render P` | `out/<name>.mp4` |
| Preview | `ugc preview P` | `out/<name>_preview.mp4`: cut + captions, half size, in seconds |
| Variants | `ugc variants P` | one export per `[[variant]]` (e.g. other hook titles) |
| Verify | `ugc verify P [--fast]` | `out/qa/<name>_verify.txt`, `out/qa/<name>_sheet.jpg` |

## Today's Work

`/today` (or `ugc today`) puts every campaign's finished edits from today in one folder, `~/Desktop/Today's Work/<Campaign>/`
(change it with `[today] folder` in `~/.ugc-editor/settings.toml`). The files are hard links: real videos that take
no extra space. Each run also clears out yesterday's; the originals stay in each campaign's `finished/<date>/`.
Renders add theirs straight away. (Optional: `ugc today --install` runs it in the background every 2 minutes.)

## Editing by deleting text

`ugc words` writes `edit.txt`: the transcript, one sentence per line. Delete a line or words in it, then run
`ugc cut` (and `ugc render`). Lines starting with `#` are cut. `#? ` marks a likely retake (the next sentence
restarts the same way); it is cut unless you remove the `#? `. Don't reword anything, only delete.

## Rules in rules.toml

- **Red zone:** the TikTok/Reels UI areas (rectangles + `ugc-editor/assets/safe_zone_mask.png`). Any caption or overlay
  touching it fails the render.
- **Text:** always TikTok Sans Bold (TikTok's "Classic" font), white with no black outline (just a faint shadow),
  and emoji are always Apple's. Locked: a project can't change it.
- **Captions:** 2-3 words, centred at x 540, fixed at y 1340, one size, re-split rather than shrunk, at most 690 px wide below y 958, never across punctuation or a pause.
- **Cuts:** every pause >= 0.15 s (10 ms RMS < -38 dB, median-smoothed) and every word gap >= 0.15 s is removed (silence inside a stretched word too),
  mid-sentence too; clips start 0.04 s before the first word (never back through the -41 dB room floor) and end
  0.02 s after the last; drawn-out last words are sped up (<= 1.4x); every piece is frame-exact.
- **Audio:** voice chain -> optional music bed (-0.7 dB, amix, volume=2) -> loudnorm -14 LUFS.

## References and the web

```
ugc browser login https://www.instagram.com     # a window opens; you sign in yourself, then close it
ugc ref https://www.instagram.com/reel/XXXX/     # yt-dlp download + sheet.jpg (a frame per cut), transcript, stats
ugc research <reel link> <reel link> --client Acme   # or @creator: their recent reels -> references/research/creator/ (overview.jpg, report.md)
ugc browser images https://www.pinterest.com/... --to <project>/pins -n 30
ugc browser shot https://example.com -o page.png
```

The browser profile lives in `~/.ugc-editor/browser`. The editor never types passwords; it only reuses a
session you signed in to.

## Needs

Homebrew `ffmpeg` (the miniconda one has no libx264; override with `UGC_FFMPEG`). Python env: `uv sync`.

## License

MIT. See [LICENSE](LICENSE).
