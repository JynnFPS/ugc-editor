"""Stage 1: rebuild the raw clip at a constant 30 fps, 1080x1920, with gap-filled audio starting at 0.

iPhone footage can start its audio late and contain gaps; timings taken from a plain audio extract then drift.
Everything downstream reads work/src30.mov and work/audio16.wav, which are guaranteed to line up.
"""
import os

import numpy as np

from . import media


def ingest(proj, cfg):
    W, H, FPS = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    src = next((os.path.join(proj, f) for f in os.listdir(proj) if f.startswith("source.")), None)
    if not src:
        raise SystemExit("no source.* in the project (run `ugc new` first)")
    work = os.path.join(proj, "work"); os.makedirs(work, exist_ok=True)
    out = os.path.join(work, "src30.mov")
    vf = (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
          f"setsar=1,format=yuv420p")
    media.run([media.FF, "-y", "-v", "error", "-i", src, "-map", "0:v:0", "-map", "0:a:0", "-vf", vf,
               "-af", "aresample=async=1:first_pts=0", "-c:v", "libx264", "-crf", "14", "-preset", "fast",
               "-c:a", "pcm_s16le", "-ar", "48000", out])
    media.run([media.FF, "-y", "-v", "error", "-i", out, "-ac", "1", "-ar", str(media.SR), os.path.join(work, "audio16.wav")])
    x = media.pcm(os.path.join(work, "audio16.wav"))
    np.save(os.path.join(work, "env.npy"), media.loudness(x))
    dur = media.duration(out)
    print(f"ingest: {os.path.basename(os.path.realpath(src))} -> work/src30.mov ({dur:.2f}s, {W}x{H} @ {FPS})")
