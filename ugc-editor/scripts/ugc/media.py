"""ffmpeg helpers and 10 ms loudness."""
import json
import os
import shutil
import subprocess

import numpy as np

# Homebrew's ffmpeg has libx264; the miniconda one first on PATH does not.
FF = os.environ.get("UGC_FFMPEG") or ("/opt/homebrew/bin/ffmpeg" if os.path.exists("/opt/homebrew/bin/ffmpeg") else shutil.which("ffmpeg"))
FP = os.path.join(os.path.dirname(FF), "ffprobe")
HOP = 0.01          # loudness frame: 10 ms
SR = 16000


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=kw.pop("text", True), stdin=subprocess.DEVNULL, **kw)
    if r.returncode:
        err = r.stderr if isinstance(r.stderr, str) else r.stderr.decode(errors="replace")
        raise SystemExit(f"command failed: {' '.join(map(str, cmd[:6]))} ...\n{err[-2000:]}")
    return r


def probe(path):
    out = run([FP, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
               "-of", "json", path]).stdout
    return json.loads(out)


def probe_tags(path):
    out = run([FP, "-v", "error", "-show_entries", "format_tags", "-of", "json", path]).stdout
    return json.loads(out).get("format", {}).get("tags", {})


def has_audio(path):
    return any(s["codec_type"] == "audio" for s in probe(path)["streams"])


def duration(path):
    return float(probe(path)["format"]["duration"])


def pcm(path, sr=SR, ss=None, t=None):
    """Mono float32 samples of a media file."""
    cmd = [FF, "-v", "error"] + (["-ss", f"{ss:.4f}"] if ss is not None else []) + ["-i", path] \
        + (["-t", f"{t:.4f}"] if t is not None else []) + ["-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def loudness(x, sr=SR):
    """RMS loudness in dB per 10 ms frame."""
    n = int(sr * HOP)
    fr = x[:len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-12)


def median_smooth(db, k):
    if k <= 1:
        return db.copy()
    p = k // 2
    padded = np.pad(db, p, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, k), axis=1)
