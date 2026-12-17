#!/usr/bin/env python3
"""Save Higgsfield results into a video's folder, and keep a record of what each one was.

Part of the media-higgsfield add-on. The Higgsfield connector makes the pictures, clips and
sounds; this script only downloads a finished result and files it. It never generates anything
and never spends credits. Uses only the Python standard library, plus ffprobe for lengths.

    python3 media.py fetch <video-folder> <kind> <name> <url> --job <id> --model <m> --prompt "..." [--credits N]
    python3 media.py fetch <video-folder> sound whoosh <url> --source epidemic --sound-id <id>
    python3 media.py list <video-folder>

<kind> is image, clip, sound or music. Files go to assets/higgsfield/<kind>s/<name>-<n>.<ext>,
with a new number per result, so a browser never shows an old one from its cache. Every file gets
a line in assets/higgsfield/manifest.json: what it is, the prompt, the model, the job id, the
credits and the date. The manifest is how anyone can tell later what was generated and how.

Download the URL exactly as the connector returned it: it is signed, and changing it breaks it.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

KINDS = ("image", "clip", "sound", "music")
EXTENSIONS = {
    "image": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"),
    "clip": (".mp4", ".mov", ".webm"),
    "sound": (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"),
    "music": (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"),
}
CONTENT_TYPES = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif",
    "image/svg+xml": ".svg", "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm",
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/mp4": ".m4a", "audio/aac": ".aac", "audio/ogg": ".ogg", "audio/flac": ".flac",
}
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TIMEOUT_S = 300
EPIDEMIC_NOTE = "Epidemic Sound: one download covers this one video. Download it again for any other video."


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def root(folder):
    return os.path.join(folder, "assets", "higgsfield")


def manifest_path(folder):
    return os.path.join(root(folder), "manifest.json")


def load_manifest(folder):
    path = manifest_path(folder)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        fail(f"Could not read {path}: {error}. Fix or move it; the script never overwrites a broken record.")
    if not isinstance(data, list):
        fail(f"{path} should hold a list of results. Fix or move it before fetching more.")
    return data


def save_manifest(folder, records):
    path = manifest_path(folder)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)


def extension(kind, url, content_type):
    path_ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if path_ext in EXTENSIONS[kind]:
        return ".jpg" if path_ext == ".jpeg" else path_ext
    type_ext = CONTENT_TYPES.get((content_type or "").split(";")[0].strip().lower())
    if type_ext in EXTENSIONS[kind]:
        return type_ext
    fail(
        f"The result is not the kind asked for ({kind}): the address ends in '{path_ext or 'nothing'}' "
        f"and the server called it '{content_type or 'nothing'}'. Check the kind, or the job's result."
    )


def next_number(folder, name):
    pattern = re.compile(rf"^{re.escape(name)}-(\d+)\.")
    numbers = [int(m.group(1)) for f in os.listdir(folder) for m in [pattern.match(f)] if m]
    return max(numbers, default=0) + 1


def download(url):
    scheme = urllib.parse.urlparse(url).scheme
    if scheme not in ("https", "file"):
        fail(f"Only https addresses can be fetched, and this one starts with '{scheme}'.")
    req = urllib.request.Request(url, headers={"User-Agent": "gorgias-video-addon"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        hint = " The link may have expired: get a fresh one from the job, never generate again." if error.code in (401, 403, 404) else ""
        fail(f"The download failed with HTTP {error.code}.{hint}")
    except (urllib.error.URLError, TimeoutError) as error:
        fail(f"The download failed: {error}. Nothing was saved. Try the same address again; it costs nothing.")


def probe(path, kind):
    if kind == "image":
        entries = "stream=width,height"
    else:
        entries = "format=duration:stream=width,height"
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", path],
            capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    data = json.loads(out or "{}")
    info = {}
    stream = next((s for s in data.get("streams", []) if s.get("width")), None)
    if stream:
        info["width"], info["height"] = stream["width"], stream["height"]
    duration = data.get("format", {}).get("duration")
    if duration and kind != "image":
        info["seconds"] = round(float(duration), 2)
    return info


def describe(info):
    parts = []
    if "width" in info:
        parts.append(f"{info['width']} x {info['height']}")
    if "seconds" in info:
        parts.append(f"{info['seconds']} s")
    return ", ".join(parts) or "size unknown"


def cmd_fetch(args):
    if not os.path.isdir(args.folder):
        fail(f"No video folder at {args.folder}. Pass the folder that holds the video's index.html.")
    if not NAME.match(args.name):
        fail(f"Name '{args.name}' should be lower case letters, numbers and dashes, such as 'hero-office'.")
    if args.source == "epidemic" and not args.sound_id:
        fail("An Epidemic Sound file needs --sound-id, so the record says which sound this video licensed.")
    data, content_type = download(args.url)
    if not data:
        fail("The download came back empty. Nothing was saved.")
    ext = extension(args.kind, args.url, content_type)
    folder = os.path.join(root(args.folder), args.kind + "s")
    os.makedirs(folder, exist_ok=True)
    number = next_number(folder, args.name)
    path = os.path.join(folder, f"{args.name}-{number}{ext}")
    with open(path, "wb") as handle:
        handle.write(data)
    info = probe(path, args.kind)
    record = {
        "file": os.path.relpath(path, args.folder),
        "kind": args.kind,
        "name": args.name,
        "take": number,
        "source": args.source,
        "job_id": args.job,
        "sound_id": args.sound_id,
        "model": args.model,
        "prompt": args.prompt,
        "credits": args.credits,
        "date": datetime.date.today().isoformat(),
        **info,
    }
    if args.source == "epidemic":
        record["licence"] = EPIDEMIC_NOTE
    records = load_manifest(args.folder)
    records.append({k: v for k, v in record.items() if v is not None})
    save_manifest(args.folder, records)
    print(f"saved {record['file']} ({describe(info)}, {len(data) // 1024} KB)")
    if args.kind == "clip":
        fps = "<fps>"
        print("to show it in a scene, turn it into pictures with the core script:")
        print(f"  <skill>/scripts/footage-frames.sh {record['file']} assets/clips/{args.name}-{number} {fps}")
    elif args.kind in ("sound", "music"):
        print("to use it, load it in the score with readStereo from <skill>/scripts/synth/sounds.ts")


def cmd_list(args):
    records = load_manifest(args.folder)
    if not records:
        print("no Higgsfield results in this video yet")
        return
    total = 0.0
    for r in records:
        credits = r.get("credits")
        total += credits or 0
        cost = f", {credits} credits" if credits is not None else ""
        what = r.get("prompt") or r.get("sound_id") or ""
        print(f"{r['file']}  ({r['kind']}, {describe(r)}{cost}, {r['date']})  {what[:70]}")
    print(f"{len(records)} results, {round(total, 2)} credits recorded")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("fetch", help="Download one finished result into the video's folder and record it")
    p.add_argument("folder", help="the video's folder, the one with index.html")
    p.add_argument("kind", choices=KINDS)
    p.add_argument("name", help="what it is, lower case with dashes, such as hero-office")
    p.add_argument("url", help="the result address, exactly as the connector returned it")
    p.add_argument("--job", help="the Higgsfield job id")
    p.add_argument("--model", help="the model that made it")
    p.add_argument("--prompt", help="the prompt, so the result can be made again or changed")
    p.add_argument("--credits", type=float, help="what it cost, from the estimate or the job")
    p.add_argument("--source", choices=("higgsfield", "epidemic"), default="higgsfield")
    p.add_argument("--sound-id", help="the Epidemic Sound id, for library sound effects")
    p.set_defaults(run=cmd_fetch)
    p = sub.add_parser("list", help="What this video holds from Higgsfield, and what it cost")
    p.add_argument("folder")
    p.set_defaults(run=cmd_list)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
