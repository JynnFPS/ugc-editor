---
description: Turn a client's brief (PDF, doc, notes, a pasted message) into that campaign's rules and settings
argument-hint: <Campaign> [brief file or pasted text]
---

Brief intake for the ugc-editor: $ARGUMENTS

1. Find the brief: a file they named or pasted text; else look in `<root>/<Campaign>/` and its `assets/` and
   `references/` for brief / SOP / guidelines files (PDF, DOCX, TXT, MD; root from `~/.claude/skills/ugc-editor/bin/ugc doctor`).
   Read all of it.
2. Pull out what matters for editing: length limits, hook and title rules, caption rules (position, style, words),
   brand name spellings and how to say/show the product, required logo/end card/CTA, music rules, things to avoid,
   deliverables (how many versions, formats, naming), deadlines, where to deliver.
3. Write it:
   - `<Campaign>/client.md`: the rules in short plain bullets under headings (Length, Hook, Captions, Brand,
     Music, Don'ts, Deliverables). Keep anything already there; mark changes.
   - `<Campaign>/client.toml`: whatever maps to editor settings (`rules.toml` keys: captions center_y /
     highlight / highlight_words, words.replace for brand spellings, audio music, fx logo, deliver drive_folder).
   - Locked house rules stay locked (TikTok Sans Bold, the red zone). If the brief asks for something else (another
     font, text in the app's UI area), write it in client.md as a conflict and ask the user what to do.
4. Reply with a short summary of the rules you saved and any conflicts or open questions.
