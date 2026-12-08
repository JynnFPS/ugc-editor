"""Trial reels: one edit, 3-5 hook titles, one export each.

  ugc trial <project> "hook one" "hook two / second line" ... [--music <file>]

Each hook becomes <name>_trial<N>.mp4 (filed in finished/<today>/ like any export). " / " splits a hook into
lines on green-screen layouts (elsewhere the title wraps by itself). Everything else is the same edit, so the
views each version gets on Instagram trial reels say which hook works; `ugc perf` keeps score
(the versions are logged as one trial group).
"""
import datetime
import json
import os

from . import config


def run(proj, hooks, music=None):
    cfg = config.load(proj)
    if not 2 <= len(hooks) <= 5:
        raise SystemExit("give 3-5 hooks (2 at least)")
    base = cfg.get("name", os.path.basename(proj))
    group = f"{base}@{datetime.date.today().isoformat()}"
    green = os.path.exists(os.path.join(proj, "scenes.toml"))
    from . import render as R_
    outs = []
    for i, h in enumerate(hooks, 1):
        lines = [x.strip() for x in h.split("/") if x.strip()]
        over = {"hook_title": lines} if green else {"fx": {"title": " ".join(lines)}}
        if music:
            over["audio"] = {"music": os.path.abspath(os.path.expanduser(music))}
        vc = config._merge(cfg, over)
        vc["name"] = f"{base}_trial{i}"
        vc["_perf"] = {"kind": "trial", "group": group, "hook": " / ".join(lines)}
        print(f"--- trial {i}/{len(hooks)}: {' / '.join(lines)}")
        outs.append({"hook": " / ".join(lines), "file": R_.render(proj, vc)})
    json.dump({"group": group, "versions": outs}, open(os.path.join(proj, "work", "trial.json"), "w"), indent=1)
    print(f"\ntrial {group}: {len(outs)} versions")
    for i, o in enumerate(outs, 1):
        print(f"  {i}. {o['hook']}\n     {o['file']}")
    print("Post them as Instagram trial reels; `ugc perf sync` later shows which hook won.")
    return outs


def main(args):
    music = None
    if "--music" in args:
        i = args.index("--music"); music = args[i + 1]; args = args[:i] + args[i + 2:]
    if len(args) < 3:
        raise SystemExit(__doc__)
    from .cli import _proj
    return run(_proj(args[0]), args[1:], music)
