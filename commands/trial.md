---
description: Make trial reels - the same edit with 3-5 different hook titles, one export each, to test on Instagram
argument-hint: <Client> [clip or edit name] [n hooks]
---

Trial reels for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. **Find the edit:** the named clip/edit in `<Client>/edits/`, else the newest one there. If it hasn't been
   edited yet, edit it first as in /edit (read `~/.claude/commands/edit.md`).
2. **Read before writing:** the transcript (`work/edit.txt`), `<Client>/client.md`, `<Client>/references/style.md`
   if it exists, what has won before (`$UGC perf report <Client>`: trial winners), and the proven hooks for the
   client's niche: `$UGC hooks suggest <niche> --client <Client>` (or `--client me` for their own videos).
   If the niche has fewer than 10 proven hooks (`$UGC hooks niches`), build it first as in /hooks
   (read `~/.claude/commands/hooks.md`, steps 1-3).
3. **Write 3-5 hooks** (default 4), each a different angle so the test means something. Base each one on a
   proven pattern from the bank (a hook that got 2x+ its creator's normal), adapted to this video, never copied
   word for word. Pick the angles from `types` for the platform it's going to: types that are common among
   outliers and rare among flops in the niche, and types that beat 1.0x on their own posts. Keep at most one
   angle that is new for them, as the test. Types: callout, question, open loop ("keep watching to see…"),
   you scenario ("You walk into…"), list, result, warning, secret, story, POV, comment reply.
   Rules: about the first thing said (never promise what the video doesn't deliver); 2-3 short lines, split with
   " / "; at most one emoji (Apple's, rendered by the editor); match the client's voice and words; plain and
   human, like a creator, not an ad.
   Show the hooks in a short numbered list, each with its proof in a few words
   ("callout: 4x your normal on Instagram", "open loop: 21x its creator's normal"), then go ahead (they can say
   "swap 3" afterwards).
4. **Render:** `$UGC trial <project> "hook 1" "hook 2 / line 2" ...` (keeps the client's music; pass
   `--music <file>` only if they ask). Then look at the first second of each export (one frame per version):
   title readable, clear of the red zone and of the face, nothing cut off.
5. Run `$UGC today`. Reply with the numbered hooks and each file in `<Client>/finished/<today>/`
   (`<name>_trial<N>.mp4`), and: post each as an Instagram **trial reel**; after a few days `/performance <Client>`
   shows which hook won.
