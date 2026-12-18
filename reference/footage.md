# Footage: editing recordings into a video

Use this when the video is built from recordings: a talk to camera, an interview, a screen walkthrough. The recordings are the base layer. ffmpeg cuts picture and sound together from an edit list. The page draws only the title, captions and graphics, on a transparent layer laid on top. The score puts music under the speech.

For a short clip inside a designed scene, such as a background or a picture in a frame, use `scripts/footage-frames.sh` and `footage()` instead (`reference/tools/capture-pipeline.md`).

## The steps

1. **Start from the footage starter.** Copy `examples/footage/` into the video's folder and follow its `README.md`. Put the recordings in `raw/`.
2. **Transcribe each recording.** `python3 <skill>/scripts/transcribe.py raw/talk.mp4 raw/talk.words.json --hint "Gorgias, product names"`. A 34-second recording takes about 10 seconds. The hint helps with names.
3. **Read the footage.** `python3 <skill>/scripts/footage-report.py report raw/*.mp4`. Read `report/report.md` and the contact sheets. They give each clip's size and length, where the shots change, where the speaker pauses, and what is said when.
4. **Fix the words.** The recogniser mishears names and numbers (a year off by ten). Ask the person who recorded it, or check against their script. List each fix in `fix` in the edit list. The fixes reach the captions; the recording is never changed.
5. **Plan the edit from the transcript.** Pick the sentences that tell the story, in the order they work best. Write each one as a cut in `edit.json`, naming its first and last words.
6. **Check it.** `edit.py check edit.json` prints each cut, what is said in it, and every risky cut point. Fix every warning before rendering.
7. **Render it.** `edit.py render edit.json` writes the cut footage, its sound, the cut timings and the words on the edit's clock. It stops if picture and sound would drift apart.
8. **Add the graphics.** The title and captions in `timeline.js` and `video.js`. Preview with the footage behind them: `npm run preview`, then open `?play`.
9. **Score it.** `npm run score`: a soft bed that ducks under the speech, mastered to −13.5 LUFS.
10. **Capture and assemble.** `capture.js index.html out/overlay --transparent`, then `assemble.sh out/overlay 30 out/mix.wav out/final.mp4 --under out/edit.mp4`. Then the usual checks: `loudness.sh`, `frame-check.py`, a contact sheet.

Claude cannot watch or listen. It plans from the transcript and the contact sheets, and measures the rest. Before the video goes out, a person watches the cut once with sound.

## The edit list

```json
{
  "width": 1080, "height": 1350, "fps": 30,
  "sources": {"talk": {"file": "raw/talk.mp4", "words": "raw/talk.words.json"}},
  "fix": {"Gorgeous": "Gorgias", "2035": "2025"},
  "cuts": [
    {"name": "hook", "source": "talk", "from": "Most teams answer", "to": "the same question twice."},
    {"name": "point", "source": "talk", "from": "So we built", "to": "before they ask.", "zoom": 1.12, "focus": [0.4, 0.3]}
  ]
}
```

| Field | What it does |
|---|---|
| `width`, `height`, `fps` | The finished frame. Recordings in another shape are cropped to fill it. |
| `sources` | Each recording, by a short name, with its transcript. |
| `fix` | Words to correct in the captions: what the recogniser heard, and what was said. |
| `from`, `to` | The cut's first and last words, copied from the transcript. Punctuation and capitals do not matter. |
| `after` | Seconds into the source to start looking for `from`, when the words appear more than once. |
| `in`, `out` | The cut in seconds of the source, instead of words. For a recording with no speech. |
| `zoom`, `focus` | A punch-in. `zoom` 1.12 is 12% closer. `focus` is where to punch in, 0 to 1 across and down. |
| `fit` | `cover` (the default) fills the frame and crops. `contain` fits the whole picture with black bars. |
| `gain` | Changes this cut's sound, in dB. For one quiet sentence. |
| `snap` | `false` keeps the exact cut points. By default each moves to the quietest moment near it. |

## How the cuts stay clean

- **Every cut point moves to the quietest moment within 0.08 s,** in the gap between words. It never moves into a word the cut keeps.
- **Picture and sound cut on the same frame,** so they stay in sync. The render checks the frame count and the sound's length against the plan. On a 34-second test both matched exactly, and the sound lined up within 0.1 ms at every cut.
- **A 12 ms fade at each cut** stops clicks.
- **The check warns** when a cut point lands on sound, which may clip a word, and when a cut runs under 0.6 s. Cuts that continue the same recording without a gap are not cuts in the sound, so they raise no warning.
- **Word times are loose,** off by up to a tenth of a second. A word the recogniser placed in silence next to a cut is left out of the captions, and the check says so.

## Editing rules

- **The strongest sentence goes first.** The first three seconds decide whether people keep watching. Move the hook to the front even if it was said later.
- **Cut whole sentences.** Drop restarts and filler phrases ("what I mean is", "you know") inside a sentence only where the sentence still reads.
- **A jump cut needs a change of framing.** Two parts of one shot side by side make the speaker twitch. Punch in (`zoom` 1.12) on one side and back to 1.0 on the next. Alternate, so the punch-in never builds up.
- **Keep the speaker's rhythm.** On a talk to camera, a cut every 3 to 6 seconds keeps it moving without feeling chopped.
- **No cut under 0.6 s.** It reads as a glitch.
- **The sound decides the cut, the picture follows.** A cut that sounds right and looks slightly off is fine. The reverse is not.

## Captions

- **On by default for social video.** Most people watch muted.
- **Five words a page at most,** breaking at sentence ends and pauses. `transcribe.py` and `edit.py` break the pages.
- **Each word lights up as it is said,** 0.08 s early (`CAPTION_LEAD`), because recognised word times run a little late. Key words keep their highlight once said (`KEY_WORDS`).
- **Captions at 52 px on a 1080 px frame,** at least 44 px. White with a soft shadow reads on any footage. Coral text does not: use the coral highlight behind the word instead.
- **Never two sets of captions.** If a recording already has burned-in text, crop past it with `zoom` and `focus`, or cover it.

## Sound

- **The speech leads.** The bed ducks 8 dB under speech, the speech sits 6 LU over it, and the master targets −13.5 LUFS. The stretches of speech come from the word timings (`speechSpans` in `scripts/synth/voice.ts`).
- **A soft bed only.** Slow, warm, few drums. A bed with builds and drops fights the voice. Set `MIX.music` to 0 for no music.
- **Recorded sound arrives already compressed.** The limiter then takes a little more off the words. Aim for a median near 1 dB; the score prints it.

## What is not built yet

- Transitions other than a hard cut, and cuts where the sound leads or trails the picture.
- Syncing two cameras by their sound. Two recordings work as separate sources, lined up by hand.
- Cleaning noisy sound beyond the voice clean-up.
