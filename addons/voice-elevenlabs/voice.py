#!/usr/bin/env python3
"""Generate voiceover lines with ElevenLabs, one take at a time, with word timings.

Part of the voice-elevenlabs add-on. Needs an ElevenLabs API key in ELEVENLABS_API_KEY, and
ffmpeg and ffprobe on the PATH. Uses only the Python standard library.

Every generation spends the user's credits, so the script never generates more than it is told:
`generate` needs --only (named lines) or --all, makes one take per line, and never retries.

    python3 voice.py check
    python3 voice.py estimate lines.json [--only hook,close | --all]
    python3 voice.py generate lines.json --only hook        # the sample, first
    python3 voice.py generate lines.json --all              # the rest, after the sample is approved
    python3 voice.py import lines.json hook take.mp3 words.json   # a take made with the ElevenLabs connector
    python3 voice.py onset take.mp3

The lines file (see lines.example.json):

    {"voice_id": "...", "model_id": "eleven_v4", "out": "assets/vo",
     "lines": {"hook": {"say": "[quickly] Text the voice reads.", "show": "Text the screen shows."}}}

`out` is relative to the lines file. Each take is saved as <line>-<n>.mp3 with a new number, so a
browser never plays an old take from its cache. `words.json` and `words.js` in the same folder
hold each line's word timings from its latest take, in milliseconds from the start of the file.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.elevenlabs.io/v1"
KEY_VAR = "ELEVENLABS_API_KEY"
OUTPUT_FORMAT = "mp3_44100_128"
TAG = re.compile(r"^\[[^\]]*\]$")
SILENCE_DB = -40
TIMEOUT_S = 180


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def api_key():
    key = os.environ.get(KEY_VAR, "").strip()
    if not key:
        fail(
            f"No ElevenLabs API key. Set {KEY_VAR} in your shell profile (for example ~/.zshrc):\n"
            f"  export {KEY_VAR}=<your key>\n"
            "Create a key at https://elevenlabs.io/app/settings/api-keys. Never put it in a project file."
        )
    return key


def request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("xi-api-key", api_key())
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:400]
        fail(f"ElevenLabs answered {err.code} for {path}: {detail}")
    except urllib.error.URLError as err:
        fail(f"Could not reach ElevenLabs: {err.reason}")


def balance():
    sub = request("GET", "/user/subscription")
    return sub.get("character_count", 0), sub.get("character_limit", 0), sub.get("tier", "?")


def load_lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        fail(f"Could not read {path}: {err}")
    lines = spec.get("lines")
    if not isinstance(lines, dict) or not lines:
        fail(f"{path} has no lines. See lines.example.json.")
    for name, line in lines.items():
        if not isinstance(line, dict) or not str(line.get("say", "")).strip():
            fail(f"Line '{name}' in {path} has no 'say' text.")
    if not spec.get("voice_id"):
        fail(f"{path} has no voice_id. Pick one from the voices table in ADDON.md, or from the user.")
    return spec


def pick(spec, only, everything):
    names = list(spec["lines"])
    if everything:
        return names
    if not only:
        fail("Name the lines to generate with --only a,b, or pass --all. Generate one sample line first.")
    chosen = [n.strip() for n in only.split(",") if n.strip()]
    unknown = [n for n in chosen if n not in spec["lines"]]
    if unknown:
        fail(f"Unknown line(s): {', '.join(unknown)}. Lines in the file: {', '.join(names)}.")
    return chosen


def out_dir(spec, lines_path):
    folder = os.path.join(os.path.dirname(os.path.abspath(lines_path)), spec.get("out", "assets/vo"))
    os.makedirs(folder, exist_ok=True)
    return folder


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def onset(path):
    """Seconds of silence before the voice starts, measured at -40 dB."""
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", path, "-af", f"silencedetect=n={SILENCE_DB}dB:d=0.03", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    start = re.search(r"silence_start: (-?[\d.]+)", out.stderr)
    end = re.search(r"silence_end: ([\d.]+)", out.stderr)
    if start and end and float(start.group(1)) <= 0.001:
        return float(end.group(1))
    return 0.0


def words_from_alignment(alignment):
    """Group character timings into words. Delivery tags such as [quickly] are dropped, so word
    numbers match the spoken words only."""
    chars = alignment["characters"]
    starts = alignment["character_start_times_seconds"]
    ends = alignment["character_end_times_seconds"]
    words, text, first, last = [], "", None, None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if text:
                words.append((text, first, last))
            text, first, last = "", None, None
            continue
        text += ch
        first = s if first is None else first
        last = e
    if text:
        words.append((text, first, last))
    return [w for w in words if not TAG.match(w[0])]


def fix_first_word(words, voice_onset):
    """The alignment can start the first word late, after a tag. The measured onset is the truth."""
    if words and voice_onset < words[0][1]:
        text, _, end = words[0]
        words[0] = (text, voice_onset, end)
    return words


def as_records(words):
    return [{"text": t, "startMs": round(s * 1000), "endMs": round(e * 1000)} for t, s, e in words]


def next_take(folder, name):
    n = 1
    while os.path.exists(os.path.join(folder, f"{name}-{n}.mp3")):
        n += 1
    return os.path.join(folder, f"{name}-{n}.mp3")


def save_words(folder, name, records):
    """Merge one line's timings into words.json, and rewrite words.js for the page."""
    path = os.path.join(folder, "words.json")
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data[name] = records
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    body = []
    for line, recs in data.items():
        body.append("  // " + " · ".join(r["text"] for r in recs))
        pairs = ", ".join(f"[{r['startMs']}, {r['endMs']}]" for r in recs)
        body.append(f"  {json.dumps(line)}: [{pairs}],")
    js = (
        "/** Word timings per voice line, in ms from the start of its file. Written by voice.py; do not edit. */\n"
        "export const WORDS = {\n" + "\n".join(body) + "\n};\n"
    )
    with open(os.path.join(folder, "words.js"), "w", encoding="utf-8") as f:
        f.write(js)


def report(name, take, records):
    starts = records[0]["startMs"] / 1000 if records else 0.0
    print(f"  {name}: {os.path.relpath(take)}  {duration(take):.2f} s, voice starts at {starts:.3f} s, {len(records)} words")


def cmd_check(_args):
    used, limit, tier = balance()
    print(f"ElevenLabs is set up. Plan: {tier}. Credits used {used:,} of {limit:,}; {limit - used:,} left.")


def cmd_estimate(args):
    spec = load_lines(args.lines)
    names = pick(spec, args.only, args.all or not args.only)
    total = 0
    for name in names:
        chars = len(spec["lines"][name]["say"])
        total += chars
        print(f"  {name}: {chars} characters")
    print(f"About {total:,} credits for one take of {len(names)} line(s), at about one credit per character.")
    if os.environ.get(KEY_VAR):
        used, limit, _ = balance()
        print(f"{limit - used:,} credits left on the account.")


def cmd_generate(args):
    spec = load_lines(args.lines)
    names = pick(spec, args.only, args.all)
    folder = out_dir(spec, args.lines)
    model = spec.get("model_id", "eleven_v4")
    before, limit, _ = balance()
    print(f"Generating {len(names)} line(s), one take each, voice {spec['voice_id']}, model {model}.")
    for name in names:
        body = {"text": spec["lines"][name]["say"], "model_id": model}
        if spec.get("voice_settings"):
            body["voice_settings"] = spec["voice_settings"]
        res = request("POST", f"/text-to-speech/{spec['voice_id']}/with-timestamps?output_format={OUTPUT_FORMAT}", body)
        take = next_take(folder, name)
        with open(take, "wb") as f:
            f.write(base64.b64decode(res["audio_base64"]))
        words = fix_first_word(words_from_alignment(res["alignment"]), onset(take))
        records = as_records(words)
        save_words(folder, name, records)
        report(name, take, records)
    after, limit, _ = balance()
    print(f"Credits used: {after - before:,}. {limit - after:,} left.")
    print("Next: copy each line's length into VO in timeline.js, then listen before generating more.")


def cmd_import(args):
    """Bring in a take made with the ElevenLabs connector: its audio and its word list."""
    spec = load_lines(args.lines)
    if args.name not in spec["lines"]:
        fail(f"Unknown line '{args.name}'.")
    folder = out_dir(spec, args.lines)
    with open(args.words, encoding="utf-8") as f:
        raw = json.load(f)
    raw = raw.get("words", raw) if isinstance(raw, dict) else raw
    words = []
    for w in raw:
        text = w.get("text") or w.get("word") or ""
        if "startMs" in w:
            s, e = w["startMs"] / 1000, w["endMs"] / 1000
        else:
            s, e = float(w.get("start", 0)), float(w.get("end", 0))
        if text.strip() and not TAG.match(text.strip()):
            words.append((text.strip(), s, e))
    take = next_take(folder, args.name)
    with open(args.audio, "rb") as src, open(take, "wb") as dst:
        dst.write(src.read())
    records = as_records(fix_first_word(words, onset(take)))
    save_words(folder, args.name, records)
    report(args.name, take, records)


def cmd_onset(args):
    print(f"{args.audio}: voice starts at {onset(args.audio):.3f} s, file runs {duration(args.audio):.2f} s.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Is the API key set, and how many credits are left?").set_defaults(run=cmd_check)
    for name, run, helptext in (
        ("estimate", cmd_estimate, "Price lines before generating. Spends nothing."),
        ("generate", cmd_generate, "One take of each named line. Spends credits."),
    ):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("lines")
        p.add_argument("--only", help="Comma-separated line names")
        p.add_argument("--all", action="store_true", help="Every line in the file")
        p.set_defaults(run=run)
    p = sub.add_parser("import", help="Save a connector take and its words in the same layout")
    p.add_argument("lines")
    p.add_argument("name")
    p.add_argument("audio")
    p.add_argument("words")
    p.set_defaults(run=cmd_import)
    p = sub.add_parser("onset", help="When the voice starts in a file")
    p.add_argument("audio")
    p.set_defaults(run=cmd_onset)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
