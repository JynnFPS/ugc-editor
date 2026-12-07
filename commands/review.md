---
description: Open a review page with today's finished edits from every campaign - play them, approve or leave notes - then act on the notes
argument-hint: [YYYY-MM-DD | notes]
---

Review for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

- No argument (or a date): run `$UGC review` (add `--day <date>` for another day) **in the background**; it opens the
  page in their browser. Tell them: every finished edit is on the page by campaign; click Approve or Needs changes,
  type what to change in the note box (it saves itself); say "done" (or type `/review notes`) when finished.
- "notes", or when they say they're done: run `$UGC review --notes` (stop the page's background task first). Then,
  for each edit marked **Needs changes**:
  - If a Claude session exists for that campaign (the user keeps one per campaign folder; check the session list),
    send it the note word for word with the file name, and say you did. Otherwise make the change here with the
    ugc-editor skill, re-export as a new version, then run `$UGC today`.
  - If a note states a lasting preference ("always", "never", "from now on", "for every video"), also save it as in
    /remember (read `~/.claude/commands/remember.md`).
- Finish with a short list: approved, sent for changes (where), not reviewed yet.
