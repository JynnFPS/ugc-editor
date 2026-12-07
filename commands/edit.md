---
description: Sort a client's inbox and edit the new raw clips with the ugc-editor
argument-hint: <Client> [clip names or "all"]
---

Edit for the ugc-editor: $ARGUMENTS

Use the ugc-editor skill and follow its workflow and QA exactly. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. If `<Client>/inbox/` has files: `$UGC sort <Client> --dry-run`, show the names, then `$UGC sort <Client>`.
2. Read `<Client>/client.md` (the client's rules) if it exists and follow it. If `<Client>/references/style.md`
   exists, read it too: its settings (style.toml) apply by themselves; follow the rest (hook format, cards, b-roll)
   per video in `project.toml` / `scenes.toml`. House rules stay locked.
3. Several new clips: `$UGC batch <Client>` edits them side by side. One clip: make its project and run `$UGC all`. Then check `edit.txt`
   retakes, and do the full QA in the skill before reporting.
4. Run `$UGC today` so the exports show up in the Desktop's Today's Work folder. Reply with each export's path
   in `<Client>/finished/<today>/` and anything QA flagged.
