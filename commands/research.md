---
description: Research a creator's editing style from Instagram reel links or their account, so a client's videos can copy it
argument-hint: <instagram reel links | @account> [for <Client>]
---

Research this for the ugc-editor: $ARGUMENTS

Use the ugc-editor skill. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

1. **Work out the target.** Instagram only, and only two kinds:
   - **Reel links** (one or more): the main way. Works without signing in. Add `--name <creator or label>` when you know who made them.
   - **One account** (@handle or profile link): researches its recent reels. Signed out, Instagram shows only about
     its first ~12 posts; that is fine, don't push the user to sign in.
   - Anything else (TikTok, YouTube, hashtags, plain niche words): say research takes Instagram reel links or an
     account, and ask for those.
   - "for <Client>" (or a client folder name under the client root, shown by `$UGC doctor`) means save it with `--client <Client>`.
     If no client is named and the conversation is about one client, use that client.
2. **Run** `$UGC research <target> [--client <Client>] [-n 8]` (in the background if over ~2 min).
   If an account gives too few usable reels, ask the user for reel links. Only if they want more of an account,
   mention `ugc browser login https://www.instagram.com` (they sign in themselves; never type their password).
3. **Look** at `overview.jpg` (one row per reel; the cyan line is where our captions sit), 2-3 reels' `sheet.jpg`,
   `report.md` and a few `transcript.txt`.
4. **Write `style.md`** in the research folder, short and concrete, with these parts:
   - **Hook:** the format of the first 1-3 s (spoken line pattern, on-screen title, first visual), with 2-3 real examples.
   - **Captions and text:** font look, case, colour, box, words per caption (we always use TikTok Sans, no outline, Apple emoji: don't copy a different font or an outline), where on screen, title or header bar.
   - **Pace:** length, a cut every N s, words per second, pauses kept or removed. Compare with our editor (0 pauses).
   - **Picture:** talking head / green screen / b-roll / screenshots / app demos, framing, zooms, transitions.
   - **Sound:** music or not, how loud, sound effects.
   - **Structure and CTA:** how a video is built from hook to end, and how it ends.
   - **To copy this in ugc-editor:** exact `project.toml` / `scenes.toml` settings to use, and anything the editor
     can't do yet. House rules stay: TikTok Sans Bold captions and the red zone are locked; if the creator does
     something different (another font, captions in the red zone), say so and ask the user before changing anything.
5. With a client, also copy `style.md` to `<Client>/references/style.md`, and write
   `<Client>/references/style.toml`: the parts of "To copy this in ugc-editor" that are editor settings (same keys as
   `rules.toml`, e.g. `[captions] highlight`, `[fx] zoom / zoom_every / title_style`, `[cuts] max_pause`), each with a
   short comment. The editor applies style.toml to every edit of that client automatically (client.toml still wins).
   Never put locked keys (caption font/weight) in it. Tell the user what it will change.
6. **Reply** with the 5-8 most useful findings and the path to `style.md`. Don't paste the whole file.
