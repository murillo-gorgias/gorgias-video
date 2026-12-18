# Footage starter

A starting point for a video cut from recordings: a talk to camera, an interview, a screen walkthrough. Copy this folder for each new edit. The skill's `reference/footage.md` explains the steps and the editing rules.

It ships without footage. Put your recordings in `raw/`; `raw/`, `out/` and `report/` stay out of git.

## Set it up

1. Copy this folder, then copy the skill's `scripts/page/runtime.js` into it.
2. Put the recordings in `raw/`, such as `raw/talk.mp4`.
3. Transcribe each one: `python3 <skill>/scripts/transcribe.py raw/talk.mp4 raw/talk.words.json --hint "Gorgias"`.
4. Read them: `python3 <skill>/scripts/footage-report.py report raw/*.mp4`, then open `report/report.md`.
5. Copy `edit.example.json` to `edit.json` and write the cuts.

## Build it

```
npm run check      # every cut, what is said in it, and any risky cut point
npm run edit       # out/edit.mp4, out/edit-sound.wav, out/edit.js, out/edit-words.js
npm run score      # out/mix.wav: the speech with a soft bed under it
npm run preview    # then open http://127.0.0.1:8787/?play, footage behind the graphics
node <skill>/scripts/capture.js index.html out/overlay --transparent
<skill>/scripts/assemble.sh out/overlay 30 out/mix.wav out/final.mp4 --under out/edit.mp4
```

Run them in this order. The page and the score read what the edit writes, so after any change to `edit.json`, run `edit`, `score`, the capture and the assembly again.

## What each file does

| File | What it holds |
|---|---|
| `edit.json` | The edit: the recordings, the cuts, the word fixes. Start from `edit.example.json`. |
| `timeline.js` | The title, the caption settings and the music's beat grid. It reads the cut timings and the words from `out/`. |
| `video.js` | The graphics layer: the title card and the captions. Transparent everywhere else. |
| `score.ts` | The sound: the edit's speech, cleaned, over a soft bed that ducks under it. |
| `index.html` | The page. It shows `out/edit.mp4` behind the graphics in the preview only. |

## What to change first

1. **The title**, in `TITLE` in `timeline.js`. It shows from frame 0, because frame 0 is the cover image.
2. **The key words**, in `KEY_WORDS`: product names and numbers that keep their coral highlight.
3. **Where the captions sit**, in `CAPTION_BOTTOM`. Keep them clear of the speaker's face and of any burned-in text.
4. **The bed**, in `PROG` and `MIX` in `score.ts`. `MIX.music` at 0 turns it off.

## What it measured when it was checked

Checked on 2026-12-18 with a 34-second talk to camera cut to 21.4 s in six cuts. The sound lined up with the source within 0.1 ms at every cut, and the picture matched it frame for frame. The finished video measured −13.5 LUFS and −4.5 dBTP, and `frame-check.py` found nothing.
