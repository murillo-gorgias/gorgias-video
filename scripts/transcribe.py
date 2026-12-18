#!/usr/bin/env python3
"""Transcribe speech locally into timed words, for captions and for planning an edit.

    python3 scripts/transcribe.py <audio-or-video> <words.json> [--model small.en] [--hint "terms"]

Writes a JSON list of words, each with text, startMs, endMs and pageBreakAfter: the caption
format in reference/speech.md. Pages break on sentence ends, on gaps over 0.6 s, and after five
words. Also prints the transcript as timed sentences, which is what an edit is planned from.

--hint passes a short list of expected terms to the recogniser, such as product names:
--hint "Gorgias, agentic e-commerce, post-sale". It helps with names. It does not fix numbers:
years and figures still need checking against the script or by the person who recorded them.

Uses whisper.cpp (checked 2026-12-18 with 1.9.6). Install it once:
    brew install whisper-cpp
    mkdir -p ~/.cache/whisper-cpp
    curl -L -o ~/.cache/whisper-cpp/ggml-small.en.bin \\
      https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin
The model is about 490 MB. WHISPER_MODELS points to another folder. A 34-second recording
takes about 10 seconds on an Apple chip. Use `small` for languages other than English.
Needs ffmpeg.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE_GAP_S = 0.6
PAGE_MAX_WORDS = 5
SENTENCE_END = (".", "!", "?")
PUNCTUATION_ONLY = set(".,!?;:-–—…\"'")


def model_path(name):
    folder = Path(os.environ.get("WHISPER_MODELS", Path.home() / ".cache" / "whisper-cpp"))
    return folder / f"ggml-{name}.bin"


def recognise(src, model, hint):
    """Run whisper-cli one word per segment; return [{text, startMs, endMs}]."""
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "speech.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)], check=True)
        stem = Path(tmp) / "out"
        cmd = ["whisper-cli", "-m", str(model), "-f", str(wav), "-ml", "1", "-sow", "-ojf", "-of", str(stem), "-np"]
        if hint:
            cmd += ["--prompt", hint]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        data = json.loads((stem.with_suffix(".json")).read_text(encoding="utf-8"))
    words = []
    for seg in data.get("transcription", []):
        text = seg["text"].strip()
        if not text:
            continue
        if set(text) <= PUNCTUATION_ONLY and words:
            words[-1]["text"] += text
            continue
        words.append({"text": text, "startMs": seg["offsets"]["from"], "endMs": seg["offsets"]["to"]})
    return words


def paginate(words):
    captions = []
    count = 0
    for i, w in enumerate(words):
        count += 1
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["startMs"] - w["endMs"]) / 1000 if nxt else 0
        page_break = nxt is None or w["text"].endswith(SENTENCE_END) or gap > PAGE_GAP_S or count >= PAGE_MAX_WORDS
        if page_break:
            count = 0
        captions.append({**w, "pageBreakAfter": page_break})
    return captions


def sentences(words):
    """Group words into sentences: [(startMs, endMs, text)]."""
    out, current = [], []
    for i, w in enumerate(words):
        current.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["startMs"] - w["endMs"]) / 1000 if nxt else 0
        if nxt is None or w["text"].endswith(SENTENCE_END) or gap > PAGE_GAP_S:
            out.append((current[0]["startMs"], current[-1]["endMs"], " ".join(x["text"] for x in current)))
            current = []
    return out


def main(argv):
    args = [a for i, a in enumerate(argv[1:], 1) if not a.startswith("--") and not argv[i - 1] in ("--model", "--hint")]
    if len(args) != 2:
        print(__doc__)
        return 2
    name = argv[argv.index("--model") + 1] if "--model" in argv else "small.en"
    hint = argv[argv.index("--hint") + 1] if "--hint" in argv else ""
    src, out = Path(args[0]), Path(args[1])
    if not src.exists():
        print(f"not found: {src}")
        return 2
    if shutil.which("whisper-cli") is None:
        print("whisper.cpp is not installed. Run:  brew install whisper-cpp  (then see the model step in this script's header)")
        return 1
    model = model_path(name)
    if not model.exists():
        print(f"No speech model at {model}. Download it:\n  mkdir -p {model.parent}\n"
              f"  curl -L -o {model} https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{model.name}")
        return 1
    try:
        words = recognise(src, model, hint)
    except subprocess.CalledProcessError as error:
        print(f"Transcription failed: {error}. Check that ffmpeg can read {src}.")
        return 1
    if not words:
        print("No speech found. Check that the file has a voice on it.")
        return 1
    captions = paginate(words)
    out.write_text(json.dumps(captions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for start, end, text in sentences(words):
        print(f"{start / 1000:7.2f} - {end / 1000:6.2f}  {text}")
    pages = sum(1 for c in captions if c["pageBreakAfter"])
    print(f"Wrote {out}: {len(captions)} words in {pages} pages. Check names and numbers before they go on screen.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
