"""ugc compare <project> [--ref <research folder>]: this edit next to the creator it copies.

Same measures as /research: length, how often the picture changes (jump cuts, cutaways, cards, zoom changes),
words per second, how much of it is talking. The reference is the campaign's newest research (references/research/*/
summary.json medians) unless --ref names one. Also printed by `ugc verify` when the campaign has research.
"""
import glob
import json
import os


def ours(proj):
    w = os.path.join(proj, "work")
    clips = json.load(open(os.path.join(w, "clips.json")))
    total = clips["total"]; words = [x for c in clips["clips"] for x in c["out_words"]]
    changes = len(clips["clips"]) - 1
    fx = os.path.join(w, "fx.json")
    if os.path.exists(fx):
        f = json.load(open(fx))
        changes += 2 * (len(f.get("cards", [])) + len(f.get("cutaways", [])))
        z = f.get("zoom", []); changes += sum(a != b for a, b in zip(z, z[1:]))
    talk = sum(x["e"] - x["s"] for x in words)
    return {"length_s": round(total, 1), "avg_shot_s": round(total / (changes + 1), 2),
            "words_per_s": round(len(words) / total, 2), "speech_share": round(min(1, talk / total), 2)}


def reference(proj, ref=None):
    if ref:
        p = os.path.join(ref, "summary.json")
    else:
        camp = os.path.dirname(os.path.dirname(os.path.abspath(proj)))
        ps = sorted(glob.glob(os.path.join(camp, "references", "research", "*", "summary.json")), key=os.path.getmtime)
        p = ps[-1] if ps else None
    if not p or not os.path.exists(p):
        return None, None
    s = json.load(open(p))
    return s["median"], s.get("label")


def lines(proj, ref=None):
    r, label = reference(proj, ref)
    if not r:
        return []
    o = ours(proj)
    out = [f"  vs reference '{label}' (median of its reels):"]
    rows = [("length", "length_s", "s"), ("a new shot every", "avg_shot_s", "s"), ("words per second", "words_per_s", ""),
            ("talking", "speech_share", "%")]
    for name, k, u in rows:
        a, b = o.get(k), r.get(k)
        if b is None:
            continue
        f = (lambda v: f"{int(v * 100)}%") if u == "%" else (lambda v: f"{v}{u}")
        out.append(f"    {name:17} ours {f(a):>7}   theirs {f(b):>7}")
    if r.get("avg_shot_s") and o["avg_shot_s"] > 1.4 * r["avg_shot_s"]:
        out.append("    -> their picture changes more often: add zooms ([fx] zoom), cutaways or cards")
    if r.get("length_s") and o["length_s"] > 1.4 * r["length_s"]:
        out.append("    -> ours runs much longer than theirs: consider trimming lines in edit.txt")
    if r.get("words_per_s") and o["words_per_s"] < 0.8 * r["words_per_s"]:
        out.append("    -> they talk faster: check every pause is cut (max_pause)")
    return out


def main(proj, args):
    ref = args[args.index("--ref") + 1] if "--ref" in args else None
    ls = lines(proj, ref)
    print("\n".join(ls) if ls else "no research for this campaign yet (/research <reel links> for <Campaign>)")
