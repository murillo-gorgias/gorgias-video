#!/usr/bin/env bash
# Turn a video clip into numbered pictures, so a scene can show it in step with the frame number.
#
#   scripts/footage-frames.sh <clip.mp4> <out-dir> <fps> [--width W] [--from S] [--to S] [--png]
#
# A browser cannot jump a playing video to an exact frame reliably, so the page never plays
# footage. It shows one picture per frame instead: `footage()` in the starter's components.js
# picks the picture for the current frame, and the capture waits for it like any image.
#
# Writes <out-dir>/0001.jpg, 0002.jpg ... at the video's frame rate, high quality JPEG.
# --png writes PNG instead and keeps transparency, for a clip with its background removed.
# --width scales the pictures to that width (height follows). --from and --to cut the clip
# first, in seconds. The clip's own sound is dropped; sound belongs in the score.
# Prints the line to paste into timeline.js. Works with any clip: a recording, stock footage,
# or one made by an add-on.
set -euo pipefail

if [ $# -lt 3 ]; then
  echo "usage: $0 <clip.mp4> <out-dir> <fps> [--width W] [--from S] [--to S] [--png]" >&2
  exit 2
fi

CLIP=$1; OUT=$2; FPS=$3; shift 3
WIDTH=""; FROM=""; TO=""; EXT=jpg
while [ $# -gt 0 ]; do
  case "$1" in
    --width) WIDTH=$2; shift 2 ;;
    --from) FROM=$2; shift 2 ;;
    --to) TO=$2; shift 2 ;;
    --png) EXT=png; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ ! -f "$CLIP" ]; then
  echo "clip not found: $CLIP" >&2
  exit 1
fi

mkdir -p "$OUT"
shopt -s nullglob
OLD=("$OUT"/[0-9]*.jpg "$OUT"/[0-9]*.png)
shopt -u nullglob
if [ ${#OLD[@]} -gt 0 ]; then
  echo "$OUT already holds ${#OLD[@]} pictures. Empty it or pick a new folder, so old pictures never mix in." >&2
  exit 1
fi

FILTER="fps=$FPS"
if [ -n "$WIDTH" ]; then FILTER="$FILTER,scale=$WIDTH:-2:flags=lanczos"; fi

ARGS=(-v error)
if [ -n "$FROM" ]; then ARGS+=(-ss "$FROM"); fi
if [ -n "$TO" ]; then ARGS+=(-to "$TO"); fi
if [ "$EXT" = png ]; then QUALITY=(-pix_fmt rgba); else QUALITY=(-q:v 2); fi
ARGS+=(-i "$CLIP" -an -vf "$FILTER" "${QUALITY[@]}" -start_number 1 "$OUT/%04d.$EXT")

ffmpeg "${ARGS[@]}"

shopt -s nullglob
PICS=("$OUT"/[0-9]*."$EXT")
shopt -u nullglob
COUNT=${#PICS[@]}
if [ "$COUNT" -eq 0 ]; then
  echo "ffmpeg wrote no pictures. Check the clip and the --from and --to times." >&2
  exit 1
fi

SIZE=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "${PICS[0]}")
SECONDS_LONG=$(python3 -c "print(round($COUNT / $FPS, 2))")
NAME=$(basename "$OUT")

echo "wrote $COUNT pictures ($SIZE, ${SECONDS_LONG} s at $FPS fps) to $OUT"
echo "add to timeline.js, with the folder path as the page sees it:"
echo "  export const CLIPS = {$NAME: {folder: '$OUT', fps: $FPS, frames: $COUNT, start: 0, ext: '$EXT'}};"
