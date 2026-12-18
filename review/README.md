# Review player

A page for reviewing a rendered video. Reviewers leave notes on exact frames or on single elements, down to one quiet sound effect, and they can rough out edits on a timeline. Claude reads the notes and the edit, then makes the changes and renders again.

## What it shows

- **The picture, sized to fit.** The page fills the window, so a square or tall video never falls below the fold. Drag the bar between picture and timeline to give either more room. Double-click the bar to reset it. The page remembers the size.
- **A timeline of layers, like an editing app.** One row per layer: picture clips with frame previews, overlays, voice, sound effects, transition sounds and music. Sound rows show the shape of each sound. Short sounds that overlap stack on extra lanes, each with its name beside it. The ruler counts bars when the video has a tempo.
- **Notes on anything.** Click a clip, even a tiny sound, and press N. The note is pinned to that clip and shows as a count on it. Notes can also sit on a frame, with an optional spot on the picture.
- **Rough edits.** Drag a clip to move it. Drag its edges to make it shorter or longer. Press C and click to cut a clip in two. Delete removes a clip. Picture clips play one after another: drag one to a new place to change the order. Sounds linked to a picture clip move with it. ⌘Z undoes.
- **The edit plays at once.** "Your edit" re-plays the current render in the new order and length. Anything the render does not hold yet, such as a clip made longer, shows striped. "As rendered" shows the video exactly as Claude made it.
- **A Changes tab** that lists every edit in plain words, and a **Copy for Claude** button that copies the notes and the changes together.

Keys: Space plays. Arrow keys step one frame, with Shift one second. N adds a note. V selects, C cuts, S splits the selected clip at the playhead. The ? button lists them all.

## Ask first: local or shared

The first time a video reaches review, ask which the person prefers:

- **Local (the default).** The page runs on this computer. Notes save to `review/notes.json` and the edit to `review/edits.json` in the video's project folder. Both stay with the project as context for later sessions. Only people at this computer can add notes.
- **Shared.** The page is published on claude.ai. Notes live in the page's database, collection `notes`, and the edit in the document `edits/current`. Colleagues can add notes from anywhere. Claude reads them with the `ArtifactData` tool.

Use their answer for every later version of that video.

## Set it up

1. Make a `review/` folder in the video's project folder.
2. Copy `player.html` in as `index.html`.
3. **Make a review copy of the master MP4** as `video.mp4`, with a keyframe every half second, and save frame 0 as `poster.jpg`. Add `review/video.mp4` to the project's `.gitignore`; keep `notes.json` and `edits.json`.

   ```
   ffmpeg -v error -y -i out/final.mp4 -c:v libx264 -preset medium -crf 18 -g 15 -keyint_min 15 -sc_threshold 0 -pix_fmt yuv420p -c:a copy -movflags +faststart review/video.mp4
   ```

   Set `-g` to half the frame rate (15 at 30 fps). A master often has a keyframe only every few seconds, and the browser must decode from the last keyframe on every jump. With one every half second, the picture follows the mouse while scrubbing and the timeline previews load fast. The copy is about 5 to 10% bigger and looks the same. For a shared page, if the copy goes over 15 MB, use `-crf 20`.
4. **Copy in the sound layers** the score wrote, so the timeline can draw them. Convert each to a small file in `review/stems/`:

   ```
   ffmpeg -v error -y -i out/ui.wav -c:a aac -b:a 96k review/stems/ui.m4a
   ```

   Take what the score wrote: `ui.wav` for interface sounds, `music.wav`, `voice.wav` or `dialogue.wav` for speech. A layer without a file still shows its clips, without the sound shape.

5. **Write `review.json`** from the timing file. List one track per layer, top to bottom as they should show:

```json
{
  "title": "Spring launch, LinkedIn",
  "version": "v2",
  "video": "video.mp4",
  "poster": "poster.jpg",
  "size": "1920×1080",
  "fps": 30,
  "duration": 16,
  "bpm": 120,
  "tracks": [
    {"id": "v1", "name": "Picture", "kind": "video", "sequence": true, "clips": [
      {"id": "hook", "label": "Hook", "start": 0, "end": 4},
      {"id": "product", "label": "Product", "start": 4, "end": 12}
    ]},
    {"id": "a1", "name": "Interface sounds", "kind": "sfx", "audio": "stems/ui.m4a", "clips": [
      {"id": "click", "label": "Click Run", "start": 7, "end": 7.12, "link": "product"}
    ]},
    {"id": "a2", "name": "Music", "kind": "music", "audio": "stems/music.m4a", "clips": [
      {"id": "score", "label": "Score, 120 BPM", "start": 0, "end": 16}
    ]}
  ],
  "markers": [{"label": "Logo lands", "t": 12.75}]
}
```

   What each part of a track means:

   | Field | What it does |
   |---|---|
   | `kind` | Sets the colour and how the row draws: `video` (frame previews), `overlay`, `voice`, `sfx`, `fx` (builds and drops), `music`. |
   | `sequence: true` | Clips play one after another with no gaps, and dragging one changes the order. Use it for the main picture track only. |
   | `audio` | The layer's sound file, used to draw the sound shapes. Optional. |
   | clip `start`, `end` | Seconds in the render. Use the exact times from the timing file. |
   | clip `link` | The id of the picture clip this clip belongs to. It then moves with that clip. With the same start and end as its picture clip, it is locked to it, as speech is to its cut. |
   | clip `in`, `out`, `source`, `sourceLength` | For footage: where the clip comes from in the source recording, and how long the recording is. The timeline then lets a clip grow only as far as the recording goes. |
   | clip `info` | A short detail shown when the clip is selected, such as "punch in 1.12×". |

   Give every clip an `id` that also names it in the timing file or the edit list, so Claude can find it from a note. For a footage edit, the cut list in `out/edit.js` maps straight onto the picture track: `name` becomes `id`, and `in`, `out`, `start`, `end` carry over. Give the voice track one clip per cut, linked to it.

   An older `review.json` with `scenes` and `moments` still works. The page turns the scenes into a picture track and the moments into markers on the ruler.

6. **Local:** start the server and open the page it prints.

   ```
   python3 <skill>/scripts/review-server.py review
   ```

   It serves the page at http://localhost:8790/, and writes every note to `review/notes.json` and every edit to `review/edits.json` the moment it changes. Stop it with Ctrl+C when the review is done.

   **Shared:** publish `index.html` as an Artifact. Send `video.mp4`, `poster.jpg`, `review.json` and the `stems/` files as its files, and declare `capabilities: {db: {}, user: {scopes: ["profile"]}}`. Reviewers need Contributor access from the Share menu to add notes and edits.

7. **Write the page's address in the video's `STORYBOARD.md`,** under a `## Review` heading: the claude.ai link for a shared page, or the server command and the `review/` folder for a local one. A later session finds the notes from there.

For the next version, replace `video.mp4` and the stems, update `review.json`, set a new `version`, and republish or reload. The notes stay. Resolve the ones the new version answers. An edit saved for an older version is set aside, and the page says so.

## Where notes and edits live

| Where the page runs | Where they save |
|---|---|
| Through `review-server.py` | `review/notes.json` and `review/edits.json` in the project folder |
| Published on claude.ai | The page's database: collection `notes`, document `edits/current` |
| Opened any other way, such as straight from the folder | This browser only. The page says so. Use Copy for Claude to hand them over. |

Each note holds its time in seconds and its frame, both in the render as it is, plus the text, the author and `open` or `done`. A note on a clip also holds `clip` (the clip's id), `track` and `target` (the layer and clip name, such as "Interface sounds › Click Run"). A note on the picture can hold a spot, `x` and `y` from 0 to 1.

`edits.json` holds the `version` it belongs to, `changes` (the edit in plain words, the same text as the Changes tab) and `tracks` (every clip as it now sits). Each clip there has `start` and `end` in the new timeline and `renderStart`, the render time of its first frame. A clip cut in two keeps its id on the first part; the other part gets an id like `hook~2` and `from: "hook"`.

## Reading them back

1. Read `review/notes.json`, or list the `notes` collection on a shared page. Sort by time and work through the open ones. A note with a `clip` is about that element only: for a sound, change that sound, not the music around it. Name each fix by its note number and frame.
2. Read `changes` in `review/edits.json`, or the `edits/current` document. Make each change in its real source: the edit list for footage cuts, the timing file for scenes and sounds. A line that says "needs a render" asks for material the current video does not have, such as more of a take.
3. Render, replace `video.mp4`, set a new `version`, and ask the person to look again. Mark a note `done` only after a person has seen the fix.
