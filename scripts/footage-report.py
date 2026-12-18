#!/usr/bin/env python3
"""Describe raw recordings so an edit can be planned without watching them.

    python3 scripts/footage-report.py <report-dir> <clip.mp4> [<clip.mp4> ...] [--every S]

For each clip it writes a contact sheet (a frame every S seconds, default: about 18 per clip)
and adds a section to <report-dir>/report.md:

- size, frame rate, length, and whether it has sound
- shot changes, where the picture jumps (a cut or a camera move)
- pauses in the speech of 0.3 s or more, the safe places to cut
- the transcript as timed sentences, when <clip>.words.json sits next to the clip
  (make it with transcribe.py first)

Read the report and the sheets, then write the edit list (reference/footage.md).
Needs ffmpeg, Pillow, and the skill's contact-sheet.py and silence.sh beside this script.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOT_THRESHOLD = 10
PAUSE_S = 0.3
SHEET_TILES = 18
SENTENCE_END = (".", "!", "?")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def probe(clip):
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,width,height,r_frame_rate,sample_rate,channels",
               "-of", "json", str(clip)]).stdout
    data = json.loads(out or "{}")
    info = {"seconds": float(data.get("format", {}).get("duration", 0))}
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and "width" not in info:
            num, den = s.get("r_frame_rate", "0/1").split("/")
            info.update(width=s["width"], height=s["height"], fps=round(int(num) / max(1, int(den)), 3))
        if s.get("codec_type") == "audio":
            info.update(sound=f"{s.get('channels')} channels at {s.get('sample_rate')} Hz")
    return info


def shots(clip):
    res = run(["ffmpeg", "-v", "error", "-i", str(clip), "-an", "-vf",
               f"scdet=threshold={SHOT_THRESHOLD},metadata=print:key=lavfi.scd.time:file=-", "-f", "null", "-"])
    return [float(t) for t in re.findall(r"lavfi\.scd\.time=([0-9.]+)", res.stdout)]


def pauses(clip):
    res = run([str(HERE / "silence.sh"), str(clip), str(PAUSE_S)])
    found = []
    for line in res.stdout.splitlines():
        m = re.match(r"\s*([0-9.]+)\s+to\s+([0-9.]+)\s+([0-9.]+) s(.*)", line)
        if m:
            found.append((float(m.group(1)), float(m.group(2)), m.group(4).strip(" ()")))
    return found


def sentences(words_file):
    if not words_file.exists():
        return None
    words = json.loads(words_file.read_text(encoding="utf-8"))
    out, current = [], []
    for w in words:
        current.append(w)
        if w["text"].endswith(SENTENCE_END) or w is words[-1]:
            out.append((current[0]["startMs"] / 1000, current[-1]["endMs"] / 1000, " ".join(x["text"] for x in current)))
            current = []
    return out


def sheet(clip, out, seconds, every):
    step = every or max(0.5, round(seconds / SHEET_TILES, 1))
    times = []
    t = 0.0
    while t < seconds - 0.05:
        times.append(round(t, 2))
        t += step
    run([sys.executable, str(HERE / "contact-sheet.py"), str(out), "--video", str(clip),
         "--at", ",".join(str(x) for x in times), "--columns", "6"])
    return step


def section(clip, report_dir, every):
    info = probe(clip)
    if "width" not in info:
        return f"## {clip.name}\n\nNo picture found. Check the file.\n"
    sheet_path = report_dir / f"{clip.stem}-sheet.png"
    step = sheet(clip, sheet_path, info["seconds"], every)
    lines = [
        f"## {clip.name}",
        "",
        f"- **File:** `{clip}`",
        f"- **Picture:** {info['width']} x {info['height']} at {info['fps']} fps, {info['seconds']:.2f} s",
        f"- **Sound:** {info.get('sound', 'none')}",
        f"- **Contact sheet:** `{sheet_path.name}`, a frame every {step} s",
    ]
    cuts = shots(clip)
    lines.append(f"- **Shot changes:** {', '.join(f'{t:.2f}' for t in cuts) if cuts else 'none: one continuous shot'}")
    gaps = pauses(clip)
    if gaps:
        lines.append("- **Pauses of 0.3 s or more** (safe places to cut):")
        lines += [f"  - {a:.2f} to {b:.2f}{f' ({note})' if note else ''}" for a, b, note in gaps]
    else:
        lines.append("- **Pauses of 0.3 s or more:** none. Cut between words, using the word times.")
    said = sentences(clip.with_suffix(".words.json"))
    if said is None:
        lines.append(f"- **Transcript:** none yet. Run `transcribe.py {clip} {clip.with_suffix('.words.json')}`.")
    else:
        lines += ["", "| From | To | Said |", "|---|---|---|"]
        lines += [f"| {a:.2f} | {b:.2f} | {text} |" for a, b, text in said]
    return "\n".join(lines) + "\n"


def main(argv):
    every = None
    if "--every" in argv:
        i = argv.index("--every")
        every = float(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if len(argv) < 3:
        print(__doc__)
        return 2
    report_dir = Path(argv[1])
    clips = [Path(a) for a in argv[2:]]
    missing = [c for c in clips if not c.exists()]
    if missing:
        print("not found: " + ", ".join(str(c) for c in missing))
        return 2
    report_dir.mkdir(parents=True, exist_ok=True)
    body = ["# Footage report", ""] + [section(c, report_dir, every) for c in clips]
    (report_dir / "report.md").write_text("\n".join(body), encoding="utf-8")
    print(f"Wrote {report_dir / 'report.md'} and {len(clips)} contact sheet(s). Read both before writing the edit list.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
