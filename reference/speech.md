# Speech: captions and voiceover

Read this when a video has a voice, a recorded clip with speech, or captions. Most Gorgias social videos have none.

## Captions are timed data

A caption file is a list of words. Each word has a start time, an end time, the text, and a flag that says whether a new caption page starts after it. Nothing else. The look of the captions is decided once, in the scene, and applied to every word.

```json
[
  {"text": "Can't", "startMs": 120, "endMs": 380, "pageBreakAfter": false},
  {"text": "keep", "startMs": 380, "endMs": 560, "pageBreakAfter": false},
  {"text": "up", "startMs": 560, "endMs": 900, "pageBreakAfter": true}
]
```

- **Timestamps are relative to the original recording,** not to the edit. When the clip is trimmed, delayed or sped up, the captions move with it as one group. Keep the clip and its captions together, and apply the trim, the delay and the speed to the group.
- **Each clip has its own caption list.** Never merge captions from several clips into one overlay.
- **A page is a few words**, one line, under about 20 characters on a phone frame. Break pages on natural pauses.
- **Highlight the word being spoken** with the coral accent or a weight change, so the eye follows the voice.

## Caption placement

- **Width:** about half the frame wide, centred.
- **Position:** 120 px from the bottom on a 1080 px frame, above the safe area. On portrait formats for Stories and Reels, lift it above the interface bar: 250 px from the bottom.
- **Size:** at least 44 px, the supporting-text minimum from `brand.md`. Inter, semibold. Ink on a frosted paper pill, or paper on ink.
- **Never over a face or over the key element** of the scene.

## Transcribing

`transcribe.py` runs Whisper locally, through whisper.cpp, and writes the caption file above. It also prints the transcript as timed sentences. It needs `brew install whisper-cpp`, a model file and ffmpeg; the script prints the steps if either is missing. A 34-second recording takes about 10 seconds.

- **Use `small.en` for English.** It is fast and accurate enough for clean speech. For other languages, use `small`.
- **Pass the names with `--hint`,** such as `--hint "Gorgias, AI Agent"`. It fixes names. Numbers stay unreliable: one year came out ten years off, then a century off. Check every number.
- **Word times run up to 0.1 s late.** Light captions 0.08 s early. For cutting, `edit.py` places cut points by the sound, not by the word times.
- **Clean the audio first** if it is noisy: a highpass at 80 Hz and a light normalise.
- **Check the result against the script.** Whisper mishears product names. Replace "Gorgeous" with "Gorgias" before the captions go on screen. Keep the timing, change the text.

## Voiceover

When the video has a voice, the voice sets the scene lengths. The video follows the voice, never the other way round.

### Where the voice comes from

- **A recording** the user supplies: one file per scene.
- **A placeholder,** free, for timing drafts: the Mac's `say` command. `say -o hook.aiff "Can't keep up with your messages?"`. Replace it with a real voice before sharing.
- **A generated voice,** with an add-on the user pays for. Only when the user asks for one. `addons/README.md` lists the add-ons and how to offer them.

### Writing what the voice reads

- **Keep two texts per line:** what the voice reads and what the screen shows. The screen keeps the real spelling ("28%"); the voice gets what it needs to say it right ("twenty-eight percent").
- **Respell names a voice may misread,** and confirm the spoken form with the user.
- **Never write acronyms with hyphens.** "B-F-C-M" reads slow and robotic, one letter at a time. Try the plain letters first.
- **Test the tricky words in a sample** before generating or recording the rest: acronyms, brand names, numbers.
- **Pace:** a calm voice reads slow for a 30-second social video. Ask for a faster read before speeding a file up. A file sped up with ffmpeg (`atempo=1.1`) keeps its pitch and sounds natural up to about 1.15×; scale the word timings by the same factor.

### Timing the video to the voice

1. **One file per scene.** Measure each one: `ffprobe -v error -show_entries format=duration -of csv=p=0 hook.mp3`.
2. **Size each scene to its line plus a breath,** then round up to the beat grid. Whole bars first. If that runs long, two-beat bars at a scene's end keep every cut and drop on a first beat.
3. **Start each line half a beat after its scene's cut,** so the drop lands before the voice and never fights it.
4. **List the lines in `VO` in the timing file:** `{file, start, seconds}` per line. The starter's `VO` is empty until then.
5. **Rebuild the score.** `scripts/synth/voice.ts` loads the lines, cleans them, ducks the music and masters a little quieter.

### Words that follow the voice

With word timings, each word on screen can turn from grey to ink as it is said, with key words in coral. That doubles as burned-in captions for viewers who watch muted. Use `spokenLine` in the starter's `components.js`. Word timings come from a generated voice, or from `transcribe.py` for a recording.

## Ducking

Music drops under the voice.

- **In a score,** `scripts/synth/voice.ts` does it: the music ducks 8 dB and the interface sounds 3 dB under each line, with an 80 ms ramp in and 350 ms out. The voice sits 6 LU over the ducked music. The master targets −13.5 LUFS with a voice, so the limiter takes about 1 dB off the words. The score prints that figure: aim for a median near 1 dB.
- **In an audio list,** give the music clip `duckUnder` with the voice clip's name. `mix-audio.py` runs a sidechain compressor: the music ducks by about 8 dB with a 20 ms attack and a 300 ms release. Listen for pumping on short pauses; lengthen the release if the music breathes between words.

## Silence

`silence.sh` finds silent stretches in a recording, for trimming the start and the end of a clip or cutting dead air.

1. It measures the file's loudness first with `loudnorm` and reads the gating threshold.
2. It uses that threshold as the silence cut-off, so a quiet recording and a loud one both work.
3. Silences shorter than 0.5 s are ignored. Gaps under 0.2 s between two silences are merged.

It prints each silence's start, end and length, and flags the leading and trailing ones.
