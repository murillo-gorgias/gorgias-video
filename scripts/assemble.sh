#!/usr/bin/env bash
# Join captured frames and a mixed audio file into the master MP4.
#
#   scripts/assemble.sh <frames-dir> <fps> <audio.wav|none> <out.mp4> [--blend K] [--under edit.mp4]
#
# Frames are the PNGs capture.js wrote (f00000.png ...). The video stream is H.264 at
# CRF 16, preset slow, yuv420p so every player opens it. Audio becomes AAC at 192 kbps.
# The output is cut to the shorter of picture and sound.
# --blend K averages every K consecutive frames into one (after capture.js --supersample K).
# --under lays the frames over a video, such as the cut footage from edit.py. Capture the page
# with --transparent so the footage shows through. The video's own sound is not used: pass the
# mix. A partial capture (--from N) lines up with the video at frame N.
set -euo pipefail

if [ $# -lt 4 ]; then
  echo "usage: $0 <frames-dir> <fps> <audio.wav|none> <out.mp4> [--blend K] [--under video.mp4]" >&2
  exit 2
fi

FRAMES=$1; FPS=$2; AUDIO=$3; OUT=$4; shift 4
BLEND=1
UNDER=""
while [ $# -gt 0 ]; do
  case "$1" in
    --blend) BLEND=$2; shift 2 ;;
    --under) UNDER=$2; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

# A glob, not `ls | head`: with pipefail, head closing the pipe early makes ls fail the script.
shopt -s nullglob
FILES=("$FRAMES"/f*.png)
shopt -u nullglob
if [ ${#FILES[@]} -eq 0 ]; then
  echo "no frames found in $FRAMES (expected f00000.png ...)" >&2
  exit 1
fi
FIRST=${FILES[0]}
COUNT=${#FILES[@]}
NUMBER=$(basename "$FIRST" .png | sed 's/^f//')
DIGITS=${#NUMBER}
START=$((10#$NUMBER))
PATTERN="$FRAMES/f%0${DIGITS}d.png"

# H.264 needs even dimensions; crop a stray pixel rather than fail.
EVEN="crop=trunc(iw/2)*2:trunc(ih/2)*2"
VF="${EVEN},format=yuv420p"
IN_RATE=$FPS
if [ "$BLEND" -gt 1 ]; then
  IN_RATE=$((FPS * BLEND))
  VF="tmix=frames=${BLEND},select='eq(mod(n\,${BLEND})\,$((BLEND - 1)))',setpts=N/(${FPS}*TB),${EVEN},format=yuv420p"
fi

INPUTS=(-framerate "$IN_RATE" -start_number "$START" -i "$PATTERN")
if [ -n "$UNDER" ]; then
  if [ ! -f "$UNDER" ]; then echo "no video at $UNDER" >&2; exit 1; fi
  if [ "$BLEND" -gt 1 ]; then echo "--under and --blend do not combine yet" >&2; exit 2; fi
  AT=$(python3 -c "print($START / $FPS)")
  INPUTS+=(-ss "$AT" -i "$UNDER")
  FILTER=(-filter_complex "[1:v]fps=${FPS},setpts=PTS-STARTPTS[base];[0:v]format=rgba,setpts=PTS-STARTPTS[top];[base][top]overlay=0:0:shortest=1,${EVEN},format=yuv420p[v]" -map "[v]")
else
  FILTER=(-vf "$VF")
fi
AUDIO_ARGS=()
if [ "$AUDIO" != "none" ]; then
  AUDIO_INDEX=1
  if [ -n "$UNDER" ]; then AUDIO_INDEX=2; fi
  INPUTS+=(-i "$AUDIO")
  if [ -n "$UNDER" ]; then FILTER+=(-map "${AUDIO_INDEX}:a"); fi
  AUDIO_ARGS=(-c:a aac -b:a 192k -shortest)
fi
ffmpeg -y -hide_banner -loglevel error -stats -threads 5 \
  "${INPUTS[@]}" "${FILTER[@]}" -r "$FPS" -c:v libx264 -preset slow -crf 16 -movflags +faststart \
  ${AUDIO_ARGS[@]+"${AUDIO_ARGS[@]}"} "$OUT"

DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
SIZE=$(du -h "$OUT" | cut -f1)
echo "Wrote $OUT: $((COUNT / BLEND)) frames at $FPS fps, ${DUR%.*} s, $SIZE"
