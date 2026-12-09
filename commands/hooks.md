---
description: Proven hooks - find the hooks that beat their creator's normal views in a niche, and which hook types work for you
argument-hint: [<niche or Client>] [@creator ...] [mine]
---

Proven hooks for the ugc-editor: $ARGUMENTS. Launcher: `UGC=~/.claude/skills/ugc-editor/bin/ugc`.

A hook is proven when its video got far more views than that creator usually gets (outlier score = views / the
creator's median; 2x+ is proven). Big accounts with normal views prove nothing, and paid posts (#ad, #sponsored,
#…partner) are left out, because their views are bought.

1. **Niche:** name it after the campaign's topic (study, gaming, fitness, AI tools …); for a client use the
   client's niche (read `<Client>/client.md`). `$UGC hooks niches` lists what's in the bank already.
2. **Creators:** use the @accounts they gave. Otherwise find 6-10 creators in that niche (web search, the
   client's `references/`, accounts from earlier /research). Prefer creators of a similar size and format
   (talking to camera, UGC, faceless text-on-screen) over celebrities and brands. Mostly TikTok
   (`tiktok:@x`: full history, no sign-in), plus Instagram (`instagram:@x`: about 12 reels signed out).
3. **Scan:** `$UGC hooks scan <niche> tiktok:@a tiktok:@b instagram:@c ...` (a few minutes: it reads the
   on-screen text and first words of each creator's top outliers and a few flops). Accounts it can't read are
   skipped; find others if fewer than 4 worked.
4. **Your own posts** (if not done in the last week, or they said "mine"): `$UGC hooks mine me`
   (or `mine <Client>`): reads every post on the accounts from `$UGC perf accounts`.
5. **Show it short:** `$UGC hooks top <niche> -n 8` and `$UGC hooks types <niche> --platform tiktok` / `instagram`.
   Reply with:
   - the 5 best proven hooks: the hook, its score (e.g. "17x her normal"), the creator, the link;
   - which hook types win and flop in this niche, per platform, next to how each type did on their own posts;
   - one line on what to try next.
   No wall of text. /trial uses the bank by itself from now on.
