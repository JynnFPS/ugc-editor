"""Stage 4b: captions over the cut + audio chain (+ music bed) -> out/<name>.mp4.

Captions are stitched into one transparent track (concat of the caption PNGs with frame-exact durations) and
overlaid in a single ffmpeg pass. Audio: voice chain, optional music bed (music_db, amix, volume=2), then a
two-pass loudnorm to [audio].loudness LUFS.
"""
import json
import os

from PIL import Image

from . import captions as C_
from . import media


def _caption_track(work, caps, total, cfg):
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    d = os.path.join(work, "capframes"); os.makedirs(d, exist_ok=True)
    blank = os.path.join(d, "blank.png"); Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    entries, t = [], 0.0
    for k, c in enumerate(caps):
        if c["s"] > t + 1e-6:
            entries.append((blank, c["s"] - t))
        full = Image.new("RGBA", (W, H), (0, 0, 0, 0)); full.alpha_composite(Image.open(c["png"]), (c["x"], c["y"]))
        p = os.path.join(d, f"{k:03d}.png"); full.save(p)
        entries.append((p, c["e"] - c["s"])); t = c["e"]
    if total > t + 1e-6:
        entries.append((blank, total - t))
    lst = os.path.join(d, "track.txt")
    with open(lst, "w") as f:
        for p, dur in entries:
            f.write(f"file '{p}'\nduration {round(dur * FPS) / FPS:.6f}\n")
        f.write(f"file '{entries[-1][0]}'\n")
    return lst


def _audio_graph(cfg, total, music, tail, mi=2):
    """voice chain (+ music bed: music_db, amix, volume=2), then `tail` (loudnorm ...) -> [a]"""
    A = cfg["audio"]
    g = [f"[0:a]{A['voice_chain']}[voice]"]
    if music:
        g.append(f"[{mi}:a]volume={A['music_db']}dB,atrim=0:{total:.4f},asetpts=PTS-STARTPTS[bed]")
        g.append(f"[voice][bed]amix=inputs=2:duration=first,volume=2,{tail}[a]")
    else:
        g.append(f"[voice]{tail}[a]")
    return ";".join(g)


def render(proj, cfg, preview=False):
    """preview=True: a fast check of the cut and captions only (no layout/effects, half size, quick encode,
    one-pass loudness) -> out/<name>_preview.mp4, not filed anywhere."""
    work = os.path.join(proj, "work")
    FPS = cfg["video"]["fps"]; A = cfg["audio"]; X = cfg["export"]
    clips = json.load(open(os.path.join(work, "clips.json"))); total = clips["total"]
    caps = C_.plan(proj, cfg, report=True)
    track = _caption_track(work, caps, total, cfg)

    music = os.path.expanduser(A.get("music") or "")
    if music and not os.path.exists(music):
        raise SystemExit(f"music bed not found: {music}")
    composed = None
    if not preview:
        from . import layout as L_
        composed = L_.layout(proj, cfg)                        # scenes.toml: backgrounds, cutout, title, headers
        from . import fx as FX_
        fxv = FX_.build(proj, cfg, composed or os.path.join(work, "cut.mov"), caps, composed=bool(composed))
        composed = fxv or composed                             # [fx]: title, zooms, cards, logo pops
    inputs = ["-i", os.path.join(work, "cut.mov"), "-f", "concat", "-safe", "0", "-i", track]
    if composed:
        inputs += ["-i", composed]
    if music:
        from . import beats as B_
        cut_times = [c["pieces"][0]["out"] for c in clips["clips"][1:]]
        words = [w for c in clips["clips"] for w in c["out_words"]]
        off, how = B_.start_for(cfg, music, cut_times, words, total)
        print(f"   music starts at {off:.2f}s in the track: {how}")
        inputs += ["-stream_loop", "-1", "-ss", f"{off:.3f}", "-i", music]
    mi = 3 if composed else 2

    ln = f"loudnorm=I={A['loudness']}:TP={A['true_peak']}:LRA=11"
    if preview:
        out_dir = os.path.join(proj, "out"); os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, cfg.get("name", os.path.basename(proj)) + "_preview.mp4")
        vfc = f"[1:v]fps={FPS},format=rgba[cap];[0:v][cap]overlay=0:0:eof_action=pass:format=auto,scale=540:960,format=yuv420p[v]"
        media.run([media.FF, "-y", "-v", "error"] + inputs + ["-filter_complex", vfc + ";" + _audio_graph(cfg, total, music, ln, mi),
                   "-map", "[v]", "-map", "[a]", "-t", f"{total:.4f}", "-c:v", "libx264", "-crf", "28", "-preset", "ultrafast",
                   "-c:a", "aac", "-b:a", "128k", out])
        print(f"preview: {out} ({total:.2f}s; cut + captions only, half size)")
        return out
    j = media.run([media.FF, "-hide_banner", "-nostats"] + inputs + [      # pass 1: measure
        "-filter_complex", _audio_graph(cfg, total, music, f"{ln}:print_format=json", mi), "-map", "[a]", "-f", "null", "-"]).stderr
    m = json.loads(j[j.rindex("{"):j.rindex("}") + 1])
    ln2 = (f"{ln}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
           f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000")
    afc = _audio_graph(cfg, total, music, ln2, mi)
    vfc = f"[1:v]fps={FPS},format=rgba[cap];[{2 if composed else 0}:v][cap]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]"

    out_dir = os.path.join(proj, "out"); os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, cfg.get("name", os.path.basename(proj)) + ".mp4")
    media.run([media.FF, "-y", "-v", "error"] + inputs + ["-filter_complex", vfc + ";" + afc,
               "-map", "[v]", "-map", "[a]", "-t", f"{total:.4f}",
               "-c:v", "libx264", "-crf", str(X["crf"]), "-preset", X["preset"], "-profile:v", "high",
               "-c:a", "aac", "-b:a", X["audio_bitrate"], "-movflags", "+faststart", out])
    if os.path.basename(os.path.dirname(proj)) == "edits":     # client layout: also file it in finished/<today>/
        import datetime, shutil
        fin = os.path.join(os.path.dirname(os.path.dirname(proj)), "finished", datetime.date.today().isoformat())
        os.makedirs(fin, exist_ok=True); shutil.copy2(out, os.path.join(fin, os.path.basename(out)))
        print(f"   filed in {fin}")
        from . import today
        today.sync(quiet=True)
        print(f"   and in {today.folder()}")
    json.dump({"out": out}, open(os.path.join(work, "render.json"), "w"))
    try:                                                       # performance database (ugc perf)
        from . import perf
        perf.log_export(proj, cfg, out, total, clips, **cfg.get("_perf", {}))
    except Exception as e:                                     # never fail a render over the log
        print(f"   (performance log skipped: {e})")
    print(f"render: {out} ({total:.2f}s, {len(caps)} captions{', music bed' if music else ''}, "
          f"{A['loudness']} LUFS target)")
    return out
