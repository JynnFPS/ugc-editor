---
description: Show what's filling the disk across campaigns and free space by deleting only files the editor can rebuild
argument-hint: [Campaign]
---

Run `~/.claude/skills/ugc-editor/bin/ugc cleanup $ARGUMENTS --old`. Show the user: free space now, the biggest
campaigns, and how much is rebuildable (in-between files only: raw clips, finished exports, assets and references
are never touched). Then ask, with the exact GB, whether to delete those rebuildable files, and say it can't be
undone (the files are remade from the raw clip if an old video ever needs re-rendering). Only on a clear yes run the
same command with `--apply` and report the space freed.

Also point out other big folders that aren't rebuildable (old `Project files/`, raw footage of finished campaigns)
and offer to move a whole finished campaign to an external drive if one is plugged in (`ls /Volumes`). Move only what
they name, after they confirm; never delete those.
