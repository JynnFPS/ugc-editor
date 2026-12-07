# ugc-editor repo

This folder is the ugc-editor: a Claude Code skill plus slash commands for editing UGC short-form videos.
The person working here is either new (just downloaded it) or maintaining the editor.

## First run: welcome them

At the start of a conversation here, run `./ugc-editor/bin/ugc doctor` quietly (ignore torchcodec warnings).
If it isn't fully set up (any NO line, or no `~/.ugc-editor/settings.toml`), this is a new person. Then, before
anything else, whatever their first message was:

1. **Welcome them** in a few short lines: what the editor does (drop raw talking clips in, get back tight
   TikTok/Reels edits: dead space and retakes cut, TikTok Sans captions out of the app's UI zones, loudness fixed,
   every export checked), and that setup takes about 5 minutes.
2. **Install:** if ffmpeg or uv is missing, tell them to run `brew install ffmpeg uv` (no Homebrew: point them to
   https://brew.sh) and wait. Then run `./setup.sh` (Python env, about 1 GB the first time; links the skill and the
   slash commands into `~/.claude/`).
3. **Personalise:** follow `commands/setup.md` step by step (read the file; the /setup command itself only appears
   in new conversations). That's the questionnaire: where their campaign folders go, how many campaigns and their
   names, details per campaign, their editing preferences.
4. **Tour** (the last step of setup.md): their folder tree, the slash commands, and how to do their first edit.
5. Tell them the slash commands work in every new Claude Code conversation from now on, in any folder, and that
   the easiest way to work is one conversation per campaign, opened in that campaign's folder.

Never put their campaigns, names, footage or personal paths in this repo: all of that lives in `~/.ugc-editor/`
and their campaign folders.

## Maintaining the editor

If it is set up, they're probably changing the editor itself. The code is `ugc-editor/scripts/ugc/`, the house rules
`ugc-editor/rules.toml`, what Claude reads when editing `ugc-editor/SKILL.md`, the slash commands `commands/`.
Keep the repo generic (no client names or personal paths). Run `./setup.sh` after adding a command so it gets linked.
