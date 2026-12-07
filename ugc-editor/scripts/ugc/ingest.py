"""Stage 1: rebuild the raw clip at a constant 30 fps, 1080x1920, with gap-filled audio starting at 0.

iPhone footage can start its audio late and contain gaps; timings taken from a plain audio extract then drift.
Everything downstream reads work/src30.mov and work/audio16.wav, which are guaranteed to line up.
Several sources (source1.*, source2.* ...: `ugc new` with more than one clip) are rebuilt one by one and joined in
that order into one src30.mov, so one video can be cut from several takes or parts.
"""
import os

import numpy as np

from . import media


def ingest(proj, cfg):
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    srcs = sorted((f for f in os.listdir(proj) if f.startswith("source")), key=lambda f: (len(f.split(".")[0]), f))
    if not srcs:
        raise SystemExit("no source.* in the project (run `ugc new` first)")
    work = os.path.join(proj, "work"); os.makedirs(work, exist_ok=True)
    out = os.path.join(work, "src30.mov")
    vf = (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
          f"setsar=1,format=yuv420p")
    parts = []
    for i, f in enumerate(srcs):
        part = out if len(srcs) == 1 else os.path.join(work, f"part{i + 1}.mov")
        media.run([media.FF, "-y", "-v", "error", "-i", os.path.join(proj, f), "-map", "0:v:0", "-map", "0:a:0", "-vf", vf,
                   "-af", "aresample=async=1:first_pts=0", "-c:v", "libx264", "-crf", "14", "-preset", "fast",
                   "-c:a", "pcm_s16le", "-ar", "48000", "-shortest", part])
        parts.append(part)
    if len(parts) > 1:                                         # join: same codec settings, so a stream copy is exact
        lst = os.path.join(work, "parts.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
        media.run([media.FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
        for p in parts:
            os.remove(p)
    src = os.path.join(proj, srcs[0])
    media.run([media.FF, "-y", "-v", "error", "-i", out, "-ac", "1", "-ar", str(media.SR), os.path.join(work, "audio16.wav")])
    x = media.pcm(os.path.join(work, "audio16.wav"))
    np.save(os.path.join(work, "env.npy"), media.loudness(x))
    dur = media.duration(out)
    print(f"ingest: {' + '.join(os.path.basename(os.path.realpath(os.path.join(proj, f))) for f in srcs)} -> work/src30.mov ({dur:.2f}s, {W}x{H} @ {FPS})")
