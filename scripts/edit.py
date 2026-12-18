#!/usr/bin/env python3
"""Cut raw recordings into one edit, picture and sound together, from an edit list.

    python3 scripts/edit.py check  edit.json      # what the edit says, and every risky cut
    python3 scripts/edit.py render edit.json      # writes the edit and its timings

The edit list (reference/footage.md has the full format):

    {"width": 1080, "height": 1350, "fps": 30,
     "sources": {"talk": {"file": "raw/talk.mp4", "words": "raw/talk.words.json"}},
     "fix": {"Gorgeous": "Gorgias"},
     "cuts": [
       {"name": "hook", "source": "talk", "from": "I think in", "to": "e-commerce."},
       {"name": "point", "source": "talk", "in": 4.0, "out": 9.5, "zoom": 1.12, "focus": [0.5, 0.3]}
     ]}

A cut names its words with `from` and `to` (the first and last words said, as the transcript
has them; `after` picks a later match), or gives `in` and `out` in seconds of the source.
Each cut point then moves to the quietest moment within 0.08 s, so no word is clipped, and
lands on a frame. `zoom` punches in (1.12 hides a jump cut), `focus` says where to punch in
(0 to 1 across and down), `fit` is cover (default) or contain, `gain` changes the sound in dB.

Paths are relative to the edit list. `render` writes, next to `out` (default out/edit):
    edit.mp4         the cut footage with its own sound, H.264 CRF 16
    edit-sound.wav   that sound alone, 44.1 kHz stereo, for the score
    edit.js          EDIT and CUTS: when each cut starts and ends in the edit, for the page and the score
    edit-words.json  the words said, on the edit's clock, with `fix` applied: the caption format
    edit-words.js    the same, as WORDS, for the page
Picture and sound are cut on the same frames, so they stay in sync. Needs ffmpeg and numpy.
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

SNAP_S = 0.08
KEEP_S = 0.01
ENVELOPE_RATE = 16000
WINDOW_S = 0.01
FADE_S = 0.012
SHORT_S = 0.6
PAGE_GAP_S = 0.6
PAGE_MAX_WORDS = 5
SENTENCE_END = (".", "!", "?")
WORD_EDGE = re.compile(r"^(\W*)(.*?)(\W*)$")


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)


# ───────── Reading the edit list ─────────

def load(path):
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"Could not read {path}: {error}")
    base = path.parent
    for key in ("width", "height", "fps", "sources", "cuts"):
        if key not in spec:
            fail(f"The edit list needs '{key}'. See the format at the top of this script.")
    sources = {}
    for name, src in spec["sources"].items():
        src = {"file": src} if isinstance(src, str) else src
        file = base / src["file"]
        if not file.exists():
            fail(f"Source '{name}': no file at {file}.")
        words_file = base / src["words"] if src.get("words") else file.with_suffix(".words.json")
        words = json.loads(words_file.read_text(encoding="utf-8")) if words_file.exists() else None
        sources[name] = {"file": file, "words": words, "probe": probe(file)}
    names = [c.get("name") for c in spec["cuts"]]
    if len(set(names)) != len(names) or None in names:
        fail("Every cut needs its own `name`.")
    for c in spec["cuts"]:
        if c.get("source") not in sources:
            fail(f"Cut '{c['name']}' names source '{c.get('source')}', which is not in `sources`.")
    return spec, sources, base


def probe(file):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", str(file)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    video = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    if video is None:
        fail(f"{file} has no picture.")
    return {"width": video["width"], "height": video["height"], "seconds": float(data["format"]["duration"]),
            "sound": any(s.get("codec_type") == "audio" for s in data["streams"])}


# ───────── Finding the cut points ─────────

def bare(text):
    return re.sub(r"[^\w']+", "", text.lower())


def find_words(words, phrase, after, cut_name, which):
    target = [bare(w) for w in phrase.split() if bare(w)]
    plain = [bare(w["text"]) for w in words]
    for i in range(len(words) - len(target) + 1):
        if words[i]["startMs"] / 1000 < after:
            continue
        if plain[i:i + len(target)] == target:
            return i, i + len(target) - 1
    fail(f"Cut '{cut_name}': could not find the words '{phrase}' ({which}) after {after} s. "
         "Copy them from the transcript exactly, or give `in` and `out` in seconds.")


def word_span(cut, words):
    """The cut's first and last word, and how far each cut point may move: (point, earliest, latest).

    A point may move into the gap between words, and a little way into the neighbouring word,
    where the recogniser's times are loose. It never moves into a word the cut keeps, and never
    past the middle of a word it drops.
    """
    if words is None:
        fail(f"Cut '{cut['name']}' names words, but its source has no transcript. Run transcribe.py first.")
    after = float(cut.get("after", 0))
    first, _ = find_words(words, cut["from"], after, cut["name"], "from")
    _, last = find_words(words, cut["to"], words[first]["startMs"] / 1000, cut["name"], "to")
    sec = lambda w, key: w[key] / 1000
    mid = lambda w: (w["startMs"] + w["endMs"]) / 2000
    start, end = sec(words[first], "startMs"), sec(words[last], "endMs")
    earliest_in = max(start - SNAP_S, mid(words[first - 1]) if first > 0 else 0.0)
    latest_out = min(end + SNAP_S, mid(words[last + 1]) if last + 1 < len(words) else end + SNAP_S)
    return (start, earliest_in, start + KEEP_S), (end, end - KEEP_S, latest_out)


def envelope(file):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-vn", "-ac", "1", "-ar", str(ENVELOPE_RATE),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    samples = np.frombuffer(raw, dtype=np.float32)
    hop = int(ENVELOPE_RATE * WINDOW_S)
    usable = len(samples) // hop * hop
    return np.sqrt((samples[:usable].reshape(-1, hop) ** 2).mean(axis=1) + 1e-12)


def quietest(env, point):
    """The quietest 10 ms window between the point's earliest and latest times."""
    t, earliest, latest = point
    lo = max(0, int(earliest / WINDOW_S))
    hi = min(len(env) - 1, int(latest / WINDOW_S))
    if hi <= lo:
        return t
    i = lo + int(np.argmin(env[lo:hi + 1]))
    return (i + 0.5) * WINDOW_S


def level(env, t):
    """Sound level in dB around t (30 ms)."""
    i = int(t / WINDOW_S)
    part = env[max(0, i - 1):i + 2]
    return 20 * math.log10(float(part.mean()) + 1e-9) if len(part) else -120.0


def on_frame(t, fps, env):
    lower, upper = math.floor(t * fps + 1e-6) / fps, math.ceil(t * fps - 1e-6) / fps
    if env is None or lower == upper:
        return round(t * fps) / fps
    return lower if level(env, lower) <= level(env, upper) else upper


def speech_level(env):
    """A typical level of the voice: the 70th percentile of the envelope, in dB."""
    return 20 * math.log10(float(np.percentile(env, 70)) + 1e-9)


def plan(spec, sources):
    fps = spec["fps"]
    envelopes = {}
    cuts, clock = [], 0.0
    for c in spec["cuts"]:
        src = sources[c["source"]]
        if src["probe"]["sound"]:
            envelopes.setdefault(c["source"], envelope(src["file"]))
        if "from" in c and "to" in c:
            p_in, p_out = word_span(c, src["words"])
        elif "in" in c and "out" in c:
            t_in, t_out = float(c["in"]), float(c["out"])
            p_in, p_out = (t_in, t_in - SNAP_S, t_in + SNAP_S), (t_out, t_out - SNAP_S, t_out + SNAP_S)
        else:
            fail(f"Cut '{c['name']}' needs `from` and `to` (words) or `in` and `out` (seconds).")
        t_in, t_out = p_in[0], p_out[0]
        if c.get("snap", True) and src["probe"]["sound"]:
            t_in, t_out = quietest(envelopes[c["source"]], p_in), quietest(envelopes[c["source"]], p_out)
        # Whole frames, so picture and sound cut together: whichever neighbouring frame is quieter.
        env = envelopes.get(c["source"])
        last_frame = math.floor(src["probe"]["seconds"] * fps) / fps
        t_in = max(0.0, on_frame(t_in, fps, env))
        t_out = min(last_frame, on_frame(t_out, fps, env))
        if t_out <= t_in:
            fail(f"Cut '{c['name']}' ends before it starts ({t_in:.2f} to {t_out:.2f} s).")
        frames = round((t_out - t_in) * fps)
        cuts.append({**c, "in": round(t_in, 4), "out": round(t_out, 4), "frames": frames,
                     "start": round(clock, 4), "end": round(clock + frames / fps, 4)})
        clock += frames / fps
    return cuts, envelopes


# ───────── Words on the edit's clock ─────────

def fix_word(text, fixes):
    lead, core, trail = WORD_EDGE.match(text).groups()
    return lead + fixes.get(core, core) + trail


QUIET_WORD_DB = 15
EDGE_S = 0.2


def silent(env, w):
    """True when the recogniser placed a word where there is no sound: it belongs elsewhere."""
    if env is None:
        return False
    lo, hi = int(w["startMs"] / 1000 / WINDOW_S), int(w["endMs"] / 1000 / WINDOW_S)
    part = env[lo:max(hi, lo + 1)]
    if len(part) == 0:
        return False
    return 20 * math.log10(float(np.median(part)) + 1e-9) < speech_level(env) - QUIET_WORD_DB


def edit_words(cuts, sources, fixes, envelopes, dropped=None):
    """Words said in each cut, on the edit's clock. Each word carries its cut's name in `cut`."""
    out = []
    for c in cuts:
        words = sources[c["source"]]["words"] or []
        env = envelopes.get(c["source"])
        for w in words:
            mid = (w["startMs"] + w["endMs"]) / 2000
            if not c["in"] <= mid < c["out"]:
                continue
            near_edge = mid - c["in"] < EDGE_S or c["out"] - mid < EDGE_S
            if near_edge and silent(env, w):
                if dropped is not None:
                    dropped.append((c["name"], w["text"], mid))
                continue
            shift = c["start"] - c["in"]
            start = max(c["start"], w["startMs"] / 1000 + shift)
            end = min(c["end"], w["endMs"] / 1000 + shift)
            out.append({"text": fix_word(w["text"], fixes), "startMs": round(start * 1000), "endMs": round(end * 1000), "cut": c["name"]})
    count = 0
    for i, w in enumerate(out):
        count += 1
        nxt = out[i + 1] if i + 1 < len(out) else None
        gap = (nxt["startMs"] - w["endMs"]) / 1000 if nxt else 0
        w["pageBreakAfter"] = nxt is None or w["text"].endswith(SENTENCE_END) or gap > PAGE_GAP_S or count >= PAGE_MAX_WORDS
        if w["pageBreakAfter"]:
            count = 0
    return out


# ───────── Check ─────────

LOUD_CUT_DB = 12


def nearest_word(words, t):
    if not words:
        return "?"
    return min(words, key=lambda w: abs((w["startMs"] + w["endMs"]) / 2000 - t))["text"]


def cmd_check(path):
    spec, sources, _ = load(path)
    cuts, envelopes = plan(spec, sources)
    dropped = []
    words = edit_words(cuts, sources, spec.get("fix", {}), envelopes, dropped)
    warnings = 0
    print(f"{'cut':<12} {'source':<10} {'in':>7} {'out':>7}   {'edit':>13}   said")
    for c in cuts:
        said = [w["text"] for w in words if w["cut"] == c["name"]]
        text = " ".join(said)
        text = text if len(text) <= 70 else text[:33] + " ... " + text[-32:]
        print(f"{c['name']:<12} {c['source']:<10} {c['in']:7.2f} {c['out']:7.2f}   {c['start']:6.2f}-{c['end']:6.2f}   {text}")
        env = envelopes.get(c["source"])
        i = cuts.index(c)
        joined = {
            "in": i > 0 and cuts[i - 1]["source"] == c["source"] and abs(cuts[i - 1]["out"] - c["in"]) < 1e-3,
            "out": i + 1 < len(cuts) and cuts[i + 1]["source"] == c["source"] and abs(cuts[i + 1]["in"] - c["out"]) < 1e-3,
        }
        for edge in ("in", "out"):
            if env is None or joined[edge]:
                continue
            loud = level(env, c[edge]) - speech_level(env)
            at_start = edge == "in" and c[edge] < 0.05
            at_end = edge == "out" and c[edge] > sources[c["source"]]["probe"]["seconds"] - 0.1
            if loud > -LOUD_CUT_DB and not (at_start or at_end):
                warnings += 1
                near = nearest_word(sources[c["source"]]["words"], c[edge])
                print(f"  ! the {edge} point at {c[edge]:.2f} s lands on sound ({loud:+.0f} dB against the voice), near '{near}'. "
                      "It may clip a word: move it, or set `in`/`out` by hand.")
        if c["end"] - c["start"] < SHORT_S:
            warnings += 1
            print(f"  ! only {c['end'] - c['start']:.2f} s long. A cut this short reads as a glitch.")
    for name, text, t in dropped:
        print(f"  note: '{text}' at {t:.2f} s in '{name}' sits in silence, so it is left out of the captions.")
    total = cuts[-1]["end"] if cuts else 0
    print(f"{len(cuts)} cuts, {total:.2f} s, {round(total * spec['fps'])} frames. {warnings} warning(s).")
    return 1 if warnings else 0


# ───────── Render ─────────

def picture_filter(c, src, spec):
    W, H = spec["width"], spec["height"]
    w, h = src["probe"]["width"], src["probe"]["height"]
    zoom = float(c.get("zoom", 1))
    fx, fy = c.get("focus", [0.5, 0.5])
    if c.get("fit", "cover") == "contain":
        s = min(W / w, H / h) * zoom
    else:
        s = max(W / w, H / h) * zoom
    sw, sh = max(W, math.ceil(w * s / 2) * 2), max(H, math.ceil(h * s / 2) * 2)
    if c.get("fit", "cover") == "contain" and zoom <= 1:
        sw, sh = math.floor(w * s / 2) * 2, math.floor(h * s / 2) * 2
        return f"scale={sw}:{sh}:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
    x, y = round((sw - W) * fx), round((sh - H) * fy)
    return f"scale={sw}:{sh}:flags=lanczos,crop={W}:{H}:{x}:{y}"


def cmd_render(path):
    spec, sources, base = load(path)
    cuts, envelopes = plan(spec, sources)
    fps = spec["fps"]
    out = base / spec.get("out", "out/edit")
    out.parent.mkdir(parents=True, exist_ok=True)
    args, parts = ["ffmpeg", "-v", "error", "-y", "-threads", "5"], []
    for i, c in enumerate(cuts):
        src = sources[c["source"]]
        seconds = c["frames"] / fps
        args += ["-ss", f"{c['in']:.4f}", "-t", f"{seconds:.4f}", "-i", str(src["file"])]
        video = f"[{i}:v]{picture_filter(c, src, spec)},fps={fps},setsar=1,format=yuv420p,trim=end_frame={c['frames']},setpts=PTS-STARTPTS[v{i}]"
        if src["probe"]["sound"]:
            gain = float(c.get("gain", 0))
            audio = (f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=end={seconds:.4f},asetpts=PTS-STARTPTS,"
                     f"apad=whole_dur={seconds:.4f},afade=t=in:d={FADE_S},afade=t=out:st={seconds - FADE_S:.4f}:d={FADE_S},"
                     f"volume={gain}dB[a{i}]")
        else:
            audio = f"anullsrc=r=44100:cl=stereo,atrim=end={seconds:.4f}[a{i}]"
        parts += [video, audio]
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(cuts)))
    parts.append(f"{joined}concat=n={len(cuts)}:v=1:a=1[v][a]")
    parts.append("[a]asplit=2[a1][a2]")
    args += ["-filter_complex", ";".join(parts),
             "-map", "[v]", "-map", "[a1]", "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p",
             "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out) + ".mp4",
             "-map", "[a2]", "-c:a", "pcm_s16le", str(out) + "-sound.wav"]
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        fail("ffmpeg could not render the edit:\n" + result.stderr.strip()[-1500:])

    words = [{k: v for k, v in w.items() if k != "cut"} for w in edit_words(cuts, sources, spec.get("fix", {}), envelopes)]
    total = cuts[-1]["end"]
    timing = {
        "width": spec["width"], "height": spec["height"], "fps": fps,
        "seconds": round(total, 4), "frames": round(total * fps),
        "cuts": [{k: c[k] for k in ("name", "source", "in", "out", "start", "end")} for c in cuts],
    }
    named = {c["name"]: {"start": c["start"], "end": c["end"]} for c in cuts}
    Path(str(out) + ".js").write_text(
        "/** Written by edit.py from the edit list. Do not edit: change the edit list and render again. */\n"
        f"export const EDIT = {json.dumps(timing, indent=2)};\n\nexport const CUTS = {json.dumps(named, indent=2)};\n",
        encoding="utf-8")
    Path(str(out) + "-words.json").write_text(json.dumps(words, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    Path(str(out) + "-words.js").write_text(
        f"/** Written by edit.py: the words said, on the edit's clock. */\nexport const WORDS = {json.dumps(words, ensure_ascii=False)};\n",
        encoding="utf-8")
    verify(out, total, fps)
    print(f"Wrote {out}.mp4, {out}-sound.wav, {out}.js and {out}-words.json: {len(cuts)} cuts, {total:.2f} s, {len(words)} words.")
    return 0


def verify(out, total, fps):
    """Picture and sound must both run the planned length, or they drift apart."""
    def length(file, stream):
        res = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-count_packets",
                              "-show_entries", "stream=nb_read_packets,duration", "-of", "json", str(file)],
                             capture_output=True, text=True, check=True)
        return json.loads(res.stdout)["streams"][0]
    frames = int(length(str(out) + ".mp4", "v:0")["nb_read_packets"])
    wav = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(out) + "-sound.wav"], capture_output=True, text=True, check=True).stdout)
    planned = round(total * fps)
    print(f"Check: picture {frames} frames (planned {planned}), sound {wav:.3f} s (planned {total:.3f} s).")
    if frames != planned or abs(wav - total) > 1 / fps:
        fail("Picture and sound do not match the plan. The edit would drift out of sync; report this.")


def main(argv):
    if len(argv) != 3 or argv[1] not in ("check", "render"):
        print(__doc__)
        return 2
    path = Path(argv[2])
    return cmd_check(path) if argv[1] == "check" else cmd_render(path)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
