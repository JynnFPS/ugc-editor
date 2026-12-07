---
description: Set up a new client / channel folder for the ugc-editor, optionally researching who to copy
argument-hint: <Client name> [instagram reel links | @account to research]
---

Set up a new client for the ugc-editor: $ARGUMENTS

Use the ugc-editor skill. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. The first word(s) before any link or @account are the client name. Run `$UGC client <Client>`
   (makes `<root>/<Client>/` with inbox/ raw/ broll/ assets/ references/ edits/ finished/).
2. If Instagram reel links or an @account were given, run the /research steps for it with
   `--client <Client>` (read `~/.claude/commands/research.md` and follow it).
3. If the user mentioned client settings (caption line, brand name spellings, music), put them in
   `<Client>/client.toml` as rules.toml overrides; rules in plain words (max length, tone, CTA) go in
   `<Client>/client.md`. Say what you wrote.
4. Reply with the folder path, and tell the user to drop raw clips in `<Client>/inbox/` and say /edit <Client>.
