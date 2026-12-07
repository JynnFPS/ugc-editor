---
description: Sort a client's inbox and edit the new raw clips with the ugc-editor
argument-hint: <Client> [clip names or "all"]
---

Edit for the ugc-editor: $ARGUMENTS

Use the ugc-editor skill and follow its workflow and QA exactly. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. If `<Client>/inbox/` has files: `$UGC sort <Client> --dry-run`, show the names, then `$UGC sort <Client>`.
2. Read `<Client>/client.md` (the client's rules) if it exists and follow it. If `<Client>/references/style.md` exists, read it too and apply its "To copy this in ugc-editor" settings
   to each project's `project.toml` / `scenes.toml` (house rules stay locked).
3. Make a project for each raw clip that has no edit yet (or the clips named), run `$UGC all`, check `edit.txt`
   retakes, and do the full QA in the skill before reporting.
4. Run `$UGC today` so the exports show up in the Desktop's Today's Work folder. Reply with each export's path
   in `<Client>/finished/<today>/` and anything QA flagged.
