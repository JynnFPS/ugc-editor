---
description: Make trial reels - the same edit with 3-5 different hook titles, one export each, to test on Instagram
argument-hint: <Client> [clip or edit name] [n hooks]
---

Trial reels for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. **Find the edit:** the named clip/edit in `<Client>/edits/`, else the newest one there. If it hasn't been
   edited yet, edit it first as in /edit (read `~/.claude/commands/edit.md`).
2. **Read before writing:** the transcript (`work/edit.txt`), `<Client>/client.md`, `<Client>/references/style.md`
   if it exists, and what has won before: `$UGC perf report <Client>` (trial winners and hook types).
3. **Write 3-5 hooks** (default 4), each a different angle so the test means something:
   callout ("Physics students!!!"), POV, curiosity/secret, result or number first, relatable problem.
   Rules: about the first thing said (never promise what the video doesn't deliver); 2-3 short lines, split with
   " / "; at most one emoji (Apple's, rendered by the editor); match the client's voice and words; plain and
   human, like a creator, not an ad. Lean towards the hook types that won before for this client.
   Show the hooks in a short numbered list, then go ahead (they can say "swap 3" afterwards).
4. **Render:** `$UGC trial <project> "hook 1" "hook 2 / line 2" ...` (keeps the client's music; pass
   `--music <file>` only if they ask). Then look at the first second of each export (one frame per version):
   title readable, clear of the red zone and of the face, nothing cut off.
5. Run `$UGC today`. Reply with the numbered hooks and each file in `<Client>/finished/<today>/`
   (`<name>_trial<N>.mp4`), and: post each as an Instagram **trial reel**; after a few days `/performance <Client>`
   shows which hook won.
