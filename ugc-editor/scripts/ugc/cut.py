"""Stage 3: zero-dead-space cut.

Which words stay: edit.txt (delete text to cut it; '#' lines are cut). It is matched back to words.json.
Where clips split: between two kept words whenever
  - the longest pause between them (10 ms RMS, median-smoothed, below cuts.pause_db) is >= cuts.max_pause, or
  - the aligned gap between them is >= cuts.max_word_gap (breaths / "um"s), or
  - a cut word sits between them.
Clip edges: start = first word - pre_word, but never back through the room floor; end = last word + post_word.
Drawn-out last word: sped up (<= max_speedup, setpts + atempo) when it is >= slow_ratio x its expected length.
Every piece is a whole number of frames and audio is trimmed to exactly the same length, so nothing drifts.

Writes work/clips.json (with each word's time on the output timeline) and work/cut.mov.
"""
import difflib
import json
import math
import os
import re

import numpy as np

from . import media
from .words import norm


def kept_mask(proj, words):
    path = os.path.join(proj, "edit.txt")
    if not os.path.exists(path):
        return [True] * len(words)
    toks = []
    for line in open(path):
        if line.lstrip().startswith("#"):
            continue
        toks += [norm(t) for t in line.split() if norm(t)]
    src = [norm(w["w"]) for w in words]
    keep = [False] * len(words)
    sm = difflib.SequenceMatcher(None, src, toks, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            keep[blk.a + k] = True
    extra = len(toks) - sum(b.size for b in sm.get_matching_blocks())
    if extra:
        print(f"   warning: {extra} word(s) in edit.txt don't match the recording (reworded?) and were ignored")
    return keep


def plan(proj, cfg):
    work = os.path.join(proj, "work")
    C, FPS = cfg["cuts"], cfg["video"]["fps"]
    words = json.load(open(os.path.join(work, "words.json")))
    db = np.load(os.path.join(work, "env.npy"))
    sm = media.median_smooth(db, C["smooth_frames"])
    H = media.HOP
    keep = kept_mask(proj, words)

    def longest_pause(t0, t1):
        x = sm[max(0, int(t0 / H)):max(0, int(t1 / H))] < C["pause_db"]
        best = cur = 0
        for v in x:
            cur = cur + 1 if v else 0; best = max(best, cur)
        return best * H

    q = sm < C["pause_db"]; quiet_runs = []; i = 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]: j += 1
            if (j - i) * H >= C["max_pause"]: quiet_runs.append((i * H, j * H))
            i = j
        else:
            i += 1

    def voiced(s0, e0):                                       # word length without the silence inside it
        return max(0.05, (e0 - s0) - sum(max(0.0, min(e0, qe) - max(s0, qs)) for qs, qe in quiet_runs))

    nch = lambda w: max(1, len(re.sub(r"[^\w]", "", w)))
    said = lambda w: w.get("sp", w["w"])                     # spoken form: "$1" is said "one dollar"
    kw = [w for w, k in zip(words, keep) if k]
    if not kw:
        raise SystemExit("cut: no words kept")
    cps = sum(nch(said(w)) for w in kw) / sum(voiced(w["s"], w["e"]) for w in kw)

    groups, prev = [], None
    for i, w in enumerate(words):
        if not keep[i]:
            continue
        if prev is None or prev != i - 1 or w["s"] - words[prev]["e"] >= C["max_word_gap"] \
                or longest_pause(words[prev]["e"], w["s"]) >= C["max_pause"]:
            groups.append([i])
        else:
            groups[-1].append(i)
        prev = i

    clips, t = [], 0.0
    for g in groups:
        first, last = words[g[0]], words[g[-1]]
        st = max(0.0, first["s"] - C["pre_word"])
        quiet = [k for k in range(int(st / H), int(first["s"] / H)) if db[k] < C["room_floor_db"]]
        if quiet:
            st = (quiet[-1] + 1) * H                          # don't start back through the room floor
        en = last["e"] + C["post_word"]
        a = math.floor(st * FPS + 1e-6) / FPS; b = math.ceil(en * FPS - 1e-6) / FPS
        # remove every quiet run >= max_pause INSIDE the clip too: the aligner sometimes stretches a word over
        # the silence after it, and a real word never holds 0.15 s of silence
        subs = [[a, b]]
        for qs, qe in quiet_runs:
            cs_, ce_ = qs + C["post_word"], qe - C["pre_word"]
            cs_ = math.ceil(cs_ * FPS - 1e-6) / FPS; ce_ = math.floor(ce_ * FPS + 1e-6) / FPS
            if ce_ - cs_ < 1 / FPS - 1e-6:
                continue
            nxt = []
            for x, y in subs:
                if ce_ <= x or cs_ >= y:
                    nxt.append([x, y]); continue
                if cs_ - x >= 1 / FPS - 1e-6: nxt.append([x, cs_])
                if y - ce_ >= 1 / FPS - 1e-6: nxt.append([ce_, y])
            subs = nxt
        act, exp = voiced(last["s"], last["e"]), nch(said(last)) / cps * C["end_lengthening"]
        speed = min(C["max_speedup"], act / exp) if act >= C["slow_ratio"] * exp else 1.0
        slow_from = max(math.floor(last["s"] * FPS) / FPS, subs[-1][0])
        parts = [(x, y, 1.0) for x, y in subs]
        if speed > 1.0:
            x, y, _ = parts.pop()
            parts += [(x, slow_from, 1.0), (slow_from, y, speed)] if slow_from > x + 1 / FPS else [(x, y, speed)]
        pieces = []
        for x, y, f in parts:
            n = round((y - x) / f * FPS)
            pieces.append({"src": [round(x, 4), round(y, 4)], "speed": round(f, 3), "frames": n, "out": round(t, 4)})
            t += n / FPS
        clips.append({"words": g, "src": [a, b], "speed": round(speed, 3), "pieces": pieces})

    def out_time(c, ts):                                      # source time -> output time inside clip c
        for p in c["pieces"]:
            x, y = p["src"]
            if ts <= y + 1e-6 or p is c["pieces"][-1]:
                return p["out"] + max(0.0, min(ts, y) - x) / p["speed"]
    for c in clips:
        c["text"] = " ".join(words[i]["w"] for i in c["words"])
        c["out_words"] = [{"w": words[i]["w"], "s": round(out_time(c, words[i]["s"]), 3),
                           "e": round(out_time(c, words[i]["e"]), 3)} for i in c["words"]]
    return clips, t, cps


def cut(proj, cfg):
    work = os.path.join(proj, "work")
    FPS, fade = cfg["video"]["fps"], cfg["cuts"]["fade"]
    clips, total, cps = plan(proj, cfg)
    src_dur = media.duration(os.path.join(work, "src30.mov"))

    vf, af, labels, k = [], [], [], 0
    for c in clips:
        for p in c["pieces"]:
            (x, y), f, n = p["src"], p["speed"], p["frames"]
            vf.append(f"[0:v]trim=start={x:.4f}:end={y:.4f},setpts=(PTS-STARTPTS)/{f},fps={FPS},"
                      f"tpad=stop_mode=clone:stop=3,trim=end_frame={n},setpts=N/({FPS}*TB)[v{k}]")
            d = n / FPS
            af.append(f"[0:a]atrim=start={x:.4f}:end={y:.4f},asetpts=PTS-STARTPTS"
                      + (f",atempo={f}" if f != 1.0 else "")
                      + f",apad,atrim=end={d:.6f},afade=t=in:d={fade},afade=t=out:st={max(0, d - fade):.6f}:d={fade}[a{k}]")
            labels.append(f"[v{k}][a{k}]"); k += 1
    fc = ";\n".join(vf + af) + ";\n" + "".join(labels) + f"concat=n={k}:v=1:a=1[v][a]"
    fcp = os.path.join(work, "cut_filter.txt"); open(fcp, "w").write(fc)
    media.run([media.FF, "-y", "-v", "error", "-i", os.path.join(work, "src30.mov"), "-/filter_complex", fcp,
               "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv420p",
               "-c:a", "pcm_s16le", "-ar", "48000", os.path.join(work, "cut.mov")])
    json.dump({"fps": FPS, "total": round(total, 4), "cps": round(cps, 2), "clips": clips},
              open(os.path.join(work, "clips.json"), "w"), indent=1)
    sped = [c for c in clips if c["speed"] > 1]
    print(f"cut: {src_dur:.2f}s -> {total:.2f}s ({len(clips)} clips, {k} pieces), pace {cps:.1f} chars/s"
          + (f", {len(sped)} drawn-out last words sped up: " + ", ".join(
              f"'{c['text'].split()[-1]}' {c['speed']}x" for c in sped) if sped else ""))
