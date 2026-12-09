---
name: ugc-editor
description: The user's own UGC short-form video editor (TikTok, Reels, Shorts, 1080x1920). Names and files raw clips by what's said, cuts every pause of 0.15 s or more (mid-sentence too) with WhisperX word timing, drops retakes, speeds up drawn-out last words, adds TikTok Sans 2-3 word captions that never touch the TikTok/Reels red zone, normalises audio, and checks the export. Also downloads reference reels (yt-dlp) and web images/screenshots (Playwright). Use when the user says "edit these", "edit this video", "cut the dead space", "remove the pauses", "caption this", "sort/name/organize my clips", "set up a client folder", "download this reel/reference", "grab images from Pinterest", or sends raw videos to edit. Replaces tight-cut.
---

# ugc-editor

The user's editor for UGC talking-head videos. One command, `ugc`, run in stages. **Run it; don't
rebuild the pipeline or write new per-campaign scripts.** If something is missing, add it to the editor.

Launcher (works from any folder):

```
UGC=~/.claude/skills/ugc-editor/bin/ugc
```

The code is in `scripts/ugc/`, house rules in `rules.toml` (in this folder), and the red-zone mask and
TikTok Sans font in `assets/`. The repo is this folder's parent (the skill link points into it); its `.venv` is the
Python env. `$UGC doctor` checks the install; `setup.sh` in the repo fixes links and the env.

Settings come in layers, each overriding the one before: `rules.toml` (house) -> `~/.ugc-editor/settings.toml`
(this person's, written by /setup; `[folders] root` says where client folders live) -> `<Client>/client.toml` ->
`<project>/project.toml`. Locked keys (TikTok Sans Bold) can't be overridden anywhere.

## Folders: every client looks the same

```
<root>/<Client>/                    root: [folders] root in settings.toml, default ~/UGC
  client.md  client.toml           the client's rules in plain words / its settings (both optional)
  inbox/  raw/  broll/  assets/  references/  edits/  finished/<YYYY-MM-DD>/
```

## Workflow

1. **New client:** `$UGC client <Client>`. Put the user's uploads in `<Client>/inbox/`.
2. **Sort:** `$UGC sort <Client> --dry-run`, show the user the names, then `$UGC sort <Client>`.
   Talking clips go to `raw/` as `<filmed date>_<first sentence>.mov`; clips without speech go to `broll/`
   (screen-recording / greenscreen / broll + length); images go to `assets/`. Exact duplicates stay in the
   inbox. `--undo` reverses the last batch.
3. **Project:** `$UGC new <Client>/raw/<clip>` (adds `--script script.txt` when the user gives the script;
   alignment is then exact). Several clips that make one video (parts, or takes to choose from):
   `$UGC new <Client>/raw/<a> <Client>/raw/<b> ...` joins them in that order. Per-video overrides go in `<Client>/edits/<clip>/project.toml`.
4. **Edit:** `$UGC all <Client>/edits/<clip>` = ingest -> words -> cut -> render -> verify.
   Or stage by stage: `ingest`, `words`, `cut`, `captions` (check only), `layout` (with a scenes.toml), `render`, `verify`.
   Many clips: `$UGC batch <Client>` edits every new raw clip, 2 at a time. To check a cut fast before the full render:
   `$UGC preview <project>` (cut + captions, half size, seconds).
5. **Retakes and trims:** after `words`, read `<project>/edit.txt` (one sentence per line). Lines starting with
   `#? ` are retakes that weren't the best take (of each run of attempts at the same sentence, the editor keeps
   the complete one with the fewest ums, stutters and unsure words; a false start mid-line gets its own line).
   Check each choice. To cut text, delete it or prefix the line with `#`. Never reword. Then `cut` and `render` again.
6. The export lands in `<project>/out/`, `<Client>/finished/<today>/` and the Desktop's **Today's Work/<Client>/**.
   **Any final export made another way** (a custom script, a re-render, a version the user approved) goes in
   `<Client>/finished/<today>/` (or the client's old `finished videos/<today>/`); then run `$UGC today` so it shows
   up in Today's Work (the user can also type /today). That folder holds only today's finished edits; each run clears out older days'.

## Rules (rules.toml; don't relax them)

- **Red zone:** no caption, title, cutout, sticker, card or logo may touch it. The render fails if one does.
- **Text (captions, titles, headers):** always TikTok Sans Bold (TikTok's Classic font), white, NO black outline,
  only a faint soft shadow; emoji are always Apple's (Apple Color Emoji, via tools/emoji.swift). Font, weight and
  outline are locked: no project, client or creator style changes them, even if a reference uses an outline.
- **Captions:** 2-3 words, centred at x 540, fixed at y 1340 for the whole video, one size, re-split instead
  of shrunk, never across . ? ! : ; or a pause.
- **Cuts:** remove every pause >= 0.15 s (10 ms RMS < -38 dB, median-smoothed), every aligned word gap
  >= 0.15 s, and silence inside a word the aligner stretched. Clips start 0.04 s before the first word,
  never back through the -41 dB room floor, and end 0.02 s after the last word. A drawn-out last word is
  sped up to at most 1.4x. Never slow a video down.
- **Audio:** voice chain, then an optional music bed (`[audio] music` in project.toml: -0.7 dB, amix,
  volume=2), then loudnorm at -14 LUFS.

## Learning from corrections

When the user corrects an edit with something that should hold next time ("always...", "never...", "for this
client...", or the same fix twice), save it as /remember does: the campaign's `client.md` (or `client.toml` when it's
a setting), or `~/.ugc-editor/notes.md` / `settings.toml` for every campaign. Say where you saved it. Read those files
before every edit, so nobody has to repeat themselves.

## QA before reporting (every time)

`verify` writes `out/qa/<name>_verify.txt` and `<name>_sheet.jpg`. Then:

1. **Sync** must say ok (0 ms is normal). Any lag fails the verify.
2. **Pauses left** should be 0, or a single one right at 0.15 s.
3. **Words:** Whisper noise doesn't matter ("2"/"two", "revision"/"revisions", a phrase repeated by the
   checker itself). A missing or cut-off word does. When unsure, re-transcribe that stretch of the
   **source** too: if the source sounds the same, it's how the speaker talks, not a cut.
4. **Read the sheet image:** the captions sit on the cyan centre line, low and clear of the tinted red. Also
   look for a hand reaching toward the phone at a clip's start or end. Verify's **hand-reach check** flags clip
   edges with sudden silent motion and saves their frames (`<name>_reach.jpg`): look at each; a real reach gets
   cut (`#` in edit.txt when it's a whole line) or reported, a talking gesture is fine.
5. **Reference:** when the campaign has research, verify compares length, shot pace and talking speed with the
   creator; act on its hints when they fit the brief.

## References and the web

- `$UGC browser login https://www.instagram.com` opens a window where **the user** signs in. Never type
  their password. The session is saved in `~/.ugc-editor/browser`.
- `$UGC ref <reel url> --client <Client>` saves `video.mp4`, `sheet.jpg` (a frame per cut), `transcript.txt`
  and `stats.json` (length, cuts, average shot, words per second) in `<Client>/references/`.
- `$UGC research <Instagram reel links | @account> --client <Client> [-n 8]` pulls those reels, or an account's
  recent short reels (no sign-in needed; signed out an account shows ~12 posts; skips anything over 3 min). Instagram only. It writes `<Client>/references/research/<label>/`: a folder per reel,
  `overview.jpg` (a row of frames per reel, cyan line = our caption line), `report.md` and `summary.json` (length,
  cut pace, words/s, hooks, post captions). The `/research` slash command (in the repo's `commands/`)
  then has you write `style.md` from it and copy it to `<Client>/references/style.md`.
- **Client rules and style:** before editing for a client, read `<Client>/client.md` (its rules: length, tone, CTA,
  don'ts) and `<Client>/references/style.md` if they exist and apply its
  "To copy this in ugc-editor" settings. Client-wide overrides go in `<Client>/client.toml` (same keys as rules.toml;
  read before each project's project.toml). Locked house rules (TikTok Sans Bold, the red zone) still win.
- `$UGC browser images <url> --to <Client>/assets/pins -n 30`, and `$UGC browser shot <url> -o file.png`.

## Layout: picture grids, app demos, green-screen cutout, hook title, headers (`ugc layout`)

When the project folder has a `scenes.toml`, `render` first builds `work/composed.mov` (the picture under the
captions); `ugc layout <project>` runs that step alone. The format is documented at the top of
`scripts/ugc/layout.py`: `[layout]` (pins folder, demos folder, title lines) and one `[[scene]]` per moment, with
`at` = the first words where it starts, a background (`grid` of 4 pictures, `image`, or `video` with
`start`/`speed`/`offset`), a cutout `spot` (`hook`, `LL`, `LR`, `TR` or `[x, y]`) and an optional `header`.

- The key sets its thresholds from the screen's own colour (bright green or faint teal), fills holes the phone's
  green-screen effect left in hair, and removes green tint. It fails if any screen is left in the cutout's corners.
- Cutouts are cropped to the speaker's highest hair point; a box is shortened (shirt cropped) so it never reaches
  the captions. It fails on any cutout box, title or header touching red, or any cutout box overlapping a caption.
- Place `LL`/`LR` so the box sits over the ground of the top picture and the top of the bottom one; check a frame
  per scene that the cutout covers no face or main subject. App demos play full screen (never a small phone);
  pick `offset` so the caption line falls on blank app background.

## Effects, captions, music, variants, b-roll

- **[fx] in project.toml / client.toml** (format at the top of `scripts/ugc/fx.py`): hook `title` (TikTok Sans Black,
  white (or yellow), no outline, ALL CAPS, Apple emoji allowed, top of frame for ~3-5 s, the shot punches in so the brows sit under it), `zoom` (punch-ins
  on jump cuts, face-anchored, chin kept above captions), `[fx.logo]` (pops when the brand is said),
  `[[fx.card]]` (app demo / screenshot card over the speaker at a phrase), `[[fx.cutaway]]` (b-roll full screen at a
  phrase). The face is tracked with Apple Vision; the render fails on red zone, face or caption overlaps.
- **Caption highlights:** `[captions] highlight = "key"` (one word: listed `highlight_words` like the brand, numbers,
  else a long word) or `"spoken"` (the word being said lights up); `highlight_color`.
- **Music:** `[audio] music` starts where the most beats land on the cuts (`music_sync = "cuts"`), or put the drop on a
  line with `music_drop_at = "<words>"`, or `music_start = <s>`.
- **Trial reels (/trial):** `$UGC trial <project> "hook 1" "hook 2 / line 2" ...` exports the same edit once per
  hook (`<name>_trial<N>.mp4`), logged as one trial group in the performance database. Hooks: 3-5 different
  angles (callout, POV, curiosity, result first, problem), 2-3 short lines split by " / ", at most one emoji.
- **Music library (/audio):** `$UGC audio pick <project> [--apply]` picks from ~/.ugc-editor/audio (TikTok chart
  tracks + Spotify fill + the person's own) by beats on the cuts, TikTok momentum (new/rising/steady; fading never),
  chart spread, use in niche outlier videos and not used by the campaign lately; library songs are set
  `[audio] library_below` (16) LU under the voice. `$UGC audio trending` snapshots the charts (run it when they're
  over 2 days old: momentum comes from comparing snapshots); `$UGC audio rising` lists what's rising;
  `$UGC audio add <file|link>`. Tokchart's paid columns (videos a day, growth) are never read.
- **Proven hooks (/hooks):** `$UGC hooks scan <niche> tiktok:@a instagram:@b ...` reads the hooks (on-screen text
  in the first seconds, first words said) of each creator's outliers (views / that creator's median, 2x+ = proven;
  paid posts left out) and a few flops, and types them (callout, question, open loop, you scenario, list, result,
  warning, secret, story, POV, comment reply). `$UGC hooks mine me|<Client>` does the same for the person's own
  posts. `$UGC hooks suggest <niche> --client <Client>` is what /trial reads: base every hook on a proven pattern,
  pick types per platform (they differ: a callout can win on Instagram and flop on TikTok), never copy one word for word.
- **Performance (/performance, /analyze):** every render logs to ~/.ugc-editor/performance.db. `$UGC perf sync` reads the
  posting accounts (`[posting] instagram / tiktok` in client.toml; the person's own under `me`, in settings.toml) and matches posts to exports by length, then
  picture; `$UGC perf report <Client>` shows trial winners and what top videos share. Use it when writing hooks.
  `$UGC analyze` opens the Analyze page (stats, what works, earnings from payment sheets in ~/.ugc-editor/payments/);
  `$UGC perf auto daily|off` only when the person chooses automatic sync.
- **Self-test:** `$UGC selftest` after changing the editor (generated clip, every rule checked, ~30 s).
- **Hook variants:** `[[variant]]` tables in project.toml, each with a `label` and any settings (e.g.
  `fx = { title = "..." }`); `$UGC variants <project>` renders `<name>_hookB.mp4` ... for testing hooks.
- **B-roll:** `$UGC broll <project>` lists the campaign's broll/ and assets/ videos (descriptions in
  `<Client>/broll/index.json`; a sheet for new ones: look at it and describe them there) next to the lines with
  times. Pick cutaways that match what's said and write them as `[[fx.cutaway]]`.
- **Slash commands** the user may type: /edit /sort /trial /hooks /analyze /performance /audio /research /new-client /today /review /remember
  /deliver /brief /cleanup /setup (files in the repo's `commands/`).

## This person's own files (never in the repo)

The repo is shared; everything personal stays on the person's computer:
- `~/.ugc-editor/settings.toml`: their preferences and client root (/setup writes it).
- `~/.ugc-editor/notes.md`: their own notes for the editor (old scripts, habits). Read it if it exists.
- `<Client>/client.md` and `client.toml`: each campaign's rules and settings.
- `~/.ugc-editor/performance.db` (posted results), `payments/` (payment sheets) and `audio/` (music library).
Never commit client names, footage or personal paths to the repo.

## Gotchas

- Use Homebrew ffmpeg (the editor does this itself); the miniconda ffmpeg first on PATH has no libx264.
- Long "torchcodec / libavutil" warnings during words/verify/sort are harmless: they come from the
  speaker-labelling library, which isn't used.
- The first `words` run downloads WhisperX large-v3 (~3 GB). Transcription runs on the Mac GPU and falls
  back to the CPU on its own.
- Background music under the voice leaves no silence to find. Tell the user before cutting.
