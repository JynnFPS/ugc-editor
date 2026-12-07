"""Stage 2: word timings with WhisperX (transcribe + wav2vec2 forced alignment).

- No script.txt: WhisperX transcribes, then aligns its own transcript.
- With script.txt: the known text is aligned directly (most accurate; no transcription errors).
  A token "display=spoken_words" shows `display` but aligns the spoken words, e.g. $17,000=seventeen_thousand_dollars.
[words.replace] in project.toml fixes brand names in the transcript, e.g. "Lumee" = "Lumi".

Writes work/words.json  [{w, s, e, score}]  (source time)  and  edit.txt  (one sentence per line, see cut.py).
"""
import json
import os
import re

import numpy as np

from . import media


def _segments_from_script(text, dur):
    disp, spoken, owner = [], [], []
    for tok in text.split():
        d, _, sp = tok.partition("=")
        disp.append(d)
        for w in (sp.split("_") if sp else [d]):
            spoken.append(w); owner.append(len(disp) - 1)
    return [{"text": " ".join(spoken), "start": 0.0, "end": dur}], disp, owner


def _fill_missing(words):
    """Words with characters the aligner can't place (e.g. '2014', '£13') get no time: interpolate them."""
    n = len(words)
    for i, w in enumerate(words):
        if w.get("s") is None:
            prev_e = next((words[j]["e"] for j in range(i - 1, -1, -1) if words[j].get("e") is not None), 0.0)
            nxt_s = next((words[j]["s"] for j in range(i + 1, n) if words[j].get("s") is not None), prev_e + 0.3)
            w["s"], w["e"], w["score"] = prev_e, max(prev_e + 0.05, nxt_s), 0.0
    return words


def transcribe(audio, cfg, model_name=None):
    """WhisperX transcription. Tries the Mac GPU backend first (whisper_device = "mps"), falls back to cpu."""
    import whisperx
    W = cfg["words"]; name = model_name or W["model"]; lang = W["language"]
    for dev in dict.fromkeys([W.get("whisper_device", "cpu"), "cpu"]):
        try:
            print(f"words: transcribing with whisper {name} ({dev}, {W['compute_type']})")
            model = whisperx.load_model(name, dev, compute_type=W["compute_type"], language=lang)
            return model.transcribe(audio, batch_size=8, language=lang)["segments"]
        except Exception as e:
            if dev == "cpu":
                raise
            print(f"   whisper on {dev} failed ({type(e).__name__}: {str(e)[:80]}); using cpu")


def word_times(proj, cfg):
    import torch
    import whisperx

    work = os.path.join(proj, "work")
    wav = os.path.join(work, "audio16.wav")
    audio = whisperx.load_audio(wav)
    dur = len(audio) / media.SR
    lang = cfg["words"]["language"]
    script = os.path.join(proj, "script.txt")
    disp = owner = None
    if os.path.exists(script):
        segments, disp, owner = _segments_from_script(open(script).read(), dur)
        print("words: aligning script.txt")
    else:
        segments = transcribe(audio, cfg)

    dev = cfg["words"]["align_device"]
    if dev == "mps" and not torch.backends.mps.is_available():
        dev = "cpu"
    try:
        am, meta = whisperx.load_align_model(language_code=lang, device=dev)
        res = whisperx.align(segments, am, meta, audio, dev, return_char_alignments=False)
    except Exception as e:                                    # some ops are missing on MPS: retry on cpu
        if dev == "cpu":
            raise
        print(f"   align on {dev} failed ({type(e).__name__}); using cpu")
        am, meta = whisperx.load_align_model(language_code=lang, device="cpu")
        res = whisperx.align(segments, am, meta, audio, "cpu", return_char_alignments=False)

    raw = [{"w": w["word"], "s": w.get("start"), "e": w.get("end"), "score": w.get("score")}
           for seg in res["segments"] for w in seg.get("words", [])]
    raw = _fill_missing(raw)

    if disp is not None and len(raw) == len(owner):           # spoken words -> display tokens
        words = []
        for w, o in zip(raw, owner):
            if words and words[-1]["_o"] == o:
                words[-1]["e"] = w["e"]; words[-1]["score"] = min(words[-1]["score"], w["score"])
                words[-1]["sp"] += " " + w["w"]
            else:
                words.append({"w": disp[o], "s": w["s"], "e": w["e"], "score": w["score"], "_o": o, "sp": w["w"]})
        for w in words:
            w.pop("_o")
            if w["sp"] == w["w"]:
                w.pop("sp")                                   # "sp" = what is said, when it differs from the text shown
    else:
        if disp is not None:
            print(f"   warning: aligner returned {len(raw)} words for {len(owner)} spoken tokens; showing spoken text")
        words = raw

    for a, b in cfg["words"].get("replace", {}).items():      # brand-name fixes
        for w in words:
            w["w"] = re.sub(rf"\b{re.escape(a)}\b", b, w["w"])
    for w in words:
        w["s"], w["e"], w["score"] = round(float(w["s"]), 3), round(float(w["e"]), 3), round(float(w["score"] or 0), 3)

    json.dump(words, open(os.path.join(work, "words.json"), "w"), indent=0)
    low = [w for w in words if w["score"] < 0.5]
    print(f"words: {len(words)} words, mean align score {np.mean([w['score'] for w in words]):.2f}, "
          f"{len(low)} low-confidence" + (": " + " ".join(f"{w['w']}@{w['s']:.2f}" for w in low[:12]) if low else ""))
    write_edit_txt(proj, words)


def sentences(words):
    """Sentences by end punctuation; a sentence that restarts its own first 3 words mid-way ("So the best app is
    So the best app for this...") is split there, so the false start becomes its own line (and a retake)."""
    out, cur = [], []
    for i, w in enumerate(words):
        if len(cur) >= 3 and [norm(words[j]["w"]) for j in cur[:3]] == \
                [norm(x["w"]) for x in words[i:i + 3]]:
            out.append(cur); cur = []
        cur.append(i)
        if w["w"][-1:] in ".?!":
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def norm(t):
    return re.sub(r"[^a-z0-9']", "", t.lower().replace("’", "'"))


FILLER = {"um", "uh", "umm", "uhh", "erm", "er", "ah", "hmm"}


def _take_score(words, idx, ref):
    """Higher = cleaner take: complete, no fillers, no stutters ("I I"), confidently aligned words."""
    ws = [norm(words[i]["w"]) for i in idx]
    complete = len(idx) >= 0.75 * ref and words[idx[-1]]["w"].rstrip()[-1:] in ".?!"
    fillers = sum(w in FILLER for w in ws)
    stutters = sum(a == b for a, b in zip(ws, ws[1:]))
    shaky = sum((words[i].get("score") or 0) < 0.4 for i in idx)
    return (3 if complete else 0) - 2 * fillers - 2 * stutters - 0.5 * shaky


def retakes(words, sents):
    """Sentences that the next sentence restarts the same way form a chain of takes. Keep the best take of each
    chain (complete, fewest fillers/stutters/unsure words; ties go to the later take), mark the others."""
    starts = lambda k: [norm(words[i]["w"]) for i in sents[k][:3]]
    drop, k, notes = set(), 0, []
    while k < len(sents):
        chain = [k]
        while chain[-1] + 1 < len(sents):
            a, b = starts(chain[-1]), starts(chain[-1] + 1)
            n = min(3, len(a), len(b))
            if n >= 2 and a[:n] == b[:n]:
                chain.append(chain[-1] + 1)
            else:
                break
        if len(chain) > 1:
            ref = len(sents[chain[-1]])                       # the last take is usually the finished one
            sc = {j: _take_score(words, sents[j], ref) for j in chain}
            best = max(chain, key=lambda j: (sc[j], j))
            drop |= set(chain) - {best}
            notes.append(f"take {chain.index(best) + 1} of {len(chain)} kept: " +
                         " ".join(words[i]["w"] for i in sents[best])[:60])
        k = chain[-1] + 1
    return drop, notes


def write_edit_txt(proj, words):
    """One sentence per line. Retakes: of each run of attempts at the same sentence, every take but the best starts
    with '#? ' (= dropped)."""
    sents = sentences(words)
    drop, notes = retakes(words, sents)
    lines = [("#? " if k in drop else "") + " ".join(words[i]["w"] for i in idx) for k, idx in enumerate(sents)]
    for n_ in notes:
        print(f"   retakes: {n_}")
    path = os.path.join(proj, "edit.txt")
    head = ("# Edit by deleting text: remove a line (or words in it) to cut them from the video.\n"
            "# Lines starting with # are cut. '#? ' marks a retake that wasn't the best take of that sentence: delete\n"
            "# the '#? ' to keep it (and add '#' to the take you don't want). Don't reword anything; only delete.\n")
    open(path, "w").write(head + "\n".join(lines) + "\n")
    n = sum(l.startswith("#?") for l in lines)
    print(f"   edit.txt: {len(lines)} sentences" + (f", {n} likely retakes marked '#?' (cut unless you unmark them)" if n else ""))
