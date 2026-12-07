---
description: Name and file everything in a client's inbox by what's said (ugc-editor)
argument-hint: <Client>
---

Run `~/.claude/skills/ugc-editor/bin/ugc sort $ARGUMENTS --dry-run`, show the user the proposed names,
then run it without `--dry-run`. Report where each file went. `--undo` reverses the last batch if the user asks.
