"""Music timing: line the music bed's beats up with the video's cuts (numpy only, no extra library).

  [audio]
  music = "~/Music/bed.wav"
  music_sync = "cuts"          # cuts: start the music where the most beats land on cuts | none: from 0
  music_start = 12.4           # or a fixed start point in the music (s); overrides music_sync
  music_drop_at = "here's the"  # optional: the music's biggest hit lands when these words are said

Beats: onset strength (spectral flux) -> tempo by autocorrelation -> a beat grid that follows the strongest onsets.
"""
import numpy as np

from . import media

SR, HOP = 22050, 512


def onset_env(path, seconds=240):
    x = media.pcm(path, SR, 0, seconds)
    n = 2048
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::HOP] * np.hanning(n)
    mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)))
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    return (flux - flux.mean()) / (flux.std() + 1e-9), x


def beats(path):
    """-> (beat times [s], tempo bpm, time of the biggest hit [s])"""
    env, x = onset_env(path)
    fps = SR / HOP
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)            # 70-180 bpm
    period = lo + int(np.argmax(ac[lo:hi]))
    best = max(range(period), key=lambda ph: env[ph::period].sum())
    grid = np.arange(best, len(env), period)
    snapped = []                                                # let each beat follow the nearest strong onset
    for g in grid:
        a, b = max(0, g - 3), min(len(env), g + 4)
        snapped.append(a + int(np.argmax(env[a:b])))
    bt = np.array(snapped) / fps
    # biggest hit: largest rise in short-term energy (a drop)
    rms = np.sqrt(np.convolve(x ** 2, np.ones(SR // 10) / (SR // 10), "same"))[::HOP][:len(env)]
    rise = np.convolve(rms, np.ones(int(fps * 2)) / int(fps * 2), "same")
    drop = (np.argmax(np.diff(rise)) + 1) / fps if len(rise) > 2 else 0.0
    return bt, 60 * fps / period, float(drop)


def start_for(cfg, music, cut_times, words, total):
    """Where in the music to start, given the video's cut times (s)."""
    A = cfg["audio"]
    if A.get("music_start") is not None:
        return float(A["music_start"]), "fixed"
    if A.get("music_drop_at"):
        toks = [t.lower().strip(".,?!") for t in A["music_drop_at"].split()]
        ws = [w["w"].lower().strip(".,?!") for w in words]
        hit = next((words[k]["s"] for k in range(len(ws)) if ws[k:k + len(toks)] == toks), None)
        if hit is None:
            raise SystemExit(f'music_drop_at: "{A["music_drop_at"]}" is not in the cut')
        _, bpm, drop = beats(music)
        return max(0.0, drop - hit), f"drop at {hit:.2f}s ({bpm:.0f} bpm)"
    if A.get("music_sync", "cuts") != "cuts" or not cut_times:
        return 0.0, "from the start"
    bt, bpm, _ = beats(music)
    cuts = np.array(cut_times)
    best, best_n = 0.0, -1
    for off in np.arange(0, max(0.01, min(bt[-1] - total, 60) if len(bt) else 0.01), 0.01):
        b = bt[(bt >= off) & (bt <= off + total)] - off
        if not len(b):
            continue
        d = np.min(np.abs(cuts[:, None] - b[None, :]), axis=1)
        n = int((d <= 0.05).sum())
        if n > best_n:
            best, best_n = float(off), n
    return round(best, 2), f"{best_n} of {len(cuts)} cuts on a beat ({bpm:.0f} bpm)"
