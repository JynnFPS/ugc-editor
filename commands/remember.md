---
description: Save a lasting editing preference so every future edit follows it (one campaign, or all of them)
argument-hint: <the rule> [for <Campaign>]
---

Remember this for future edits: $ARGUMENTS

Save it where the editor reads it, then say in one line where it went:
- **One campaign** ("for Acme", or said in that campaign's session/folder): add a bullet to `<root>/<Campaign>/client.md`
  (create it with a `# <Campaign>: client rules` heading). If it is a setting the editor has (caption height, words
  per caption, cut tightness, music, highlight style, brand spellings: see `rules.toml`), also set it in
  `<root>/<Campaign>/client.toml`.
- **Every campaign**: a setting goes in `~/.ugc-editor/settings.toml`; anything else as a bullet in
  `~/.ugc-editor/notes.md`.
- Use the user's own words, short. If it contradicts something already saved, replace that line and say so.
- Never write it into the editor repo, and never change the locked house rules (TikTok Sans Bold, the red zone):
  if they ask for that, explain they're locked.
(`<root>` is the campaigns folder shown by `~/.claude/skills/ugc-editor/bin/ugc doctor`.)
