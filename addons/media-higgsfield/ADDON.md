# Add-on: pictures, footage and sound with Higgsfield

## What it adds

Generated media for a video, through the Higgsfield connector. It covers five jobs:

- **Pictures:** backgrounds, places, objects and textures.
- **Footage:** short video clips, often made by animating an approved picture.
- **Fixes to the video's own assets:** sharper pictures and clips, a background removed, a clip reshaped to another format.
- **Sound effects:** from the Epidemic Sound library, or generated.
- **A music track,** only when the user asks for one outright.

Every result is saved into the video's folder as an ordinary file. The video renders on any computer, with or without this add-on.

## What it costs

Every generation spends the user's Higgsfield credits, on their own plan. Prices from free quotes on 2026-12-17:

| Job | About |
|---|---|
| A picture, default model | 0.75 credits |
| A 5-second clip, default model | 35 credits |
| A 3-second generated sound effect | 0.75 credits |
| A 30-second instrumental track | 4.4 credits |
| A 5-second clip reshaped to 1080p | 64 credits |

Library sound effects use the plan's download allowance, not credits. Prices change: always quote the exact request before spending.

## Is it ready?

The session has tools named `mcp__higgsfield__…`. Call `balance`. It prints the plan, the credits left and any free generations.

If the tools are missing, or `balance` asks the user to sign in, the add-on is not set up. Say so, point to the setup below, and offer the free ways in "Without it" in `addons/README.md`.

## Set it up

The user needs a Higgsfield account with credits. Then, once per computer (checked 2026-12-17):

1. In a terminal: `claude mcp add --transport http higgsfield https://mcp.higgsfield.ai/mcp`
2. In Claude Code, type `/mcp`, pick `higgsfield`, and sign in in the browser.
3. Start a new session and ask Claude to check the add-on.

Claude never signs in, creates an account or buys credits for the user.

## How to use it

### Rules that hold for every job

These rules exist because a generation spends credits the moment it starts.

1. **Price it first.** Quote the exact request with `estimate_image_cost`, `estimate_video_cost` or `estimate_audio_cost`, or `get_cost: true` on the fix tools. Say the price before generating. A quote costs nothing and returns a `quote_ref`. Generate with `params: {"ref": "<quote_ref>"}` so the job matches the quote.
2. **One result, then wait for approval.** Set `count: 1`. Show the result and wait for a yes before the next one. Never batch a whole set up front.
3. **Cheap before costly.** Approve a picture (under 1 credit) before animating it into a clip (about 35).
4. **Never send the same request twice.** A second call is a second charge. When a call times out, wait on its job id with `jobs_wait`. Never submit it again.
5. **Ask which balance pays.** A response with `unlim_choice` submits nothing. Ask the user whether to use their allowance or their credits, then repeat the call with `use_unlim` set to their answer. Use free generations only when the user asks.
6. **Record the cost.** Pass the quoted credits to `media.py fetch --credits`, so `media.py list` shows what the video has spent.

### Before the first generation in a session

- Call `get_memory` once, as the connector asks.
- Call `get_preferences`. If it shows a working folder, results go there. Never create a Higgsfield project unless the user asks for one.
- The connector's own preview window does not show in Claude Code. Show every result yourself: open the saved picture, or a contact sheet of a clip (`scripts/contact-sheet.py --video`).

### What never gets generated

- **The Gorgias logo, wordmark or brand marks.** They come from `/brand/` (`reference/brand.md`).
- **The product's interface.** It is recreated in code, so it stays sharp and correct.
- **Words in a picture.** Generated text comes out garbled. Set text on the page instead.
- **A real person's likeness, or another company's logo or product.**

Generated media is for what code cannot draw: places, people at work, objects, textures, real-world footage.

### Pictures

1. Write the prompt. Name the use case (`use_case`, such as `places` or `product`) and an aspect ratio that matches the frame or the slot it fills.
2. Quote it, then generate with `generate_image`, `model: "auto"` and `count: 1`.
3. Wait with `jobs_wait` (at most 15 seconds a call; call again while it runs).
4. Save it: `python3 <skill>/addons/media-higgsfield/media.py fetch <video> image <name> <url> --job <id> --model <model> --prompt "<prompt>" --credits <n>`. Pass the result address exactly as returned. It is signed, and changing it breaks it.
5. Put it in the scene with `img('assets/higgsfield/images/<file>')` from `components.js`.

### Footage

1. Make and approve a still first (Pictures above).
2. Quote the clip: `generate_video`, `model: "auto"`, the approved picture's job id in `medias` with role `start_image`, the aspect ratio, and the length the scene needs (`duration`). Describe the motion in the prompt: camera move, speed, what moves.
3. Generate, wait with `jobs_wait`, then save it: `media.py fetch <video> clip <name> <url> --job <id> ...`.
4. Turn it into pictures with the core script: `<skill>/scripts/footage-frames.sh <clip> assets/clips/<name> <fps>`, at the video's frame rate. Paste the line it prints into `CLIPS` in `timeline.js`.
5. In the scene, call `footage(el, CLIPS.<name>, seconds)` on every frame. The clip's own sound is dropped; the score makes the sound.

Motion on top of footage follows `reference/motion.md`, like everything else.

### Fixes to the video's own assets

The fix tools take a Higgsfield media id. For a file on this computer, upload it first: `media_upload` with its file name, a `curl -X PUT --upload-file <file> "<upload_url>"`, then `media_confirm`. A generated result can use its job id directly.

| Fix | Tool | Note |
|---|---|---|
| Sharper or bigger picture | `upscale_image` | Pass the source width and height. 2k or 4k. |
| Sharper clip | `upscale_video` | `topaz` needs no sizes. Above 30 fps doubles the cost. |
| Background removed | `remove_background` | Works on pictures and clips. Turn a cut-out clip into pictures with `footage-frames.sh --png` to keep the transparency. |
| A clip in another format | `reframe` | It fills the new edges. Over 15 seconds needs a resolution and the length. |

Save each result with `media.py fetch`, like a generated one.

### Sound effects

The skill's own interface sounds come first (`reference/sound.md`). Use this for real-world sounds the synth cannot make, such as a door, a crowd or a page turning.

1. **From the library:** `search_sound_effects` with the sound described in words. Pick by title and length, and let the user hear it with `preview_sound_effect` when they can.
2. **Download it once for this video:** `download_sound_effect`, then `media.py fetch <video> sound <name> <url> --source epidemic --sound-id <id>`. One download covers one video. Never reuse the file or the link in another video; download it again there.
3. **Generated, when nothing in the library fits:** `generate_audio` with `model: "mirelo_text_to_audio"`, the prompt and a `duration` in seconds. Save it with `media.py fetch <video> sound <name> <url> ...`.
4. **In the score:** `readStereo` from `scripts/synth/sounds.ts` loads the file. Place it on the effects bus at a time from `timeline.js`, then re-level it with `sfx-prominence.py`.

### A music track, only when asked outright

The skill's music is made in code (`reference/sound.md`), and that stays the default. Generate a track only when the user asks for one in plain words, such as "use a generated track". When they ask for music in general, build the score.

1. Quote it: `generate_audio` with `model: "elevenlabs_music_v2_5"`, `force_instrumental: true`, and a `duration` about 2 seconds longer than the video.
2. Generate one, save it with `media.py fetch <video> music <name> <url> ...`.
3. Find its beats: `python3 <skill>/scripts/beat-finder.py <track>`. Set the beat grid in `timeline.js` to its tempo and first downbeat, so the cuts land on its beats.
4. In the score, load it with `readStereo`, cut it to length with `fitTo`, and put it on the music bus. The score still ducks it, mixes the interface sounds and masters, as for a code-made score.

### A voice

The `voice-elevenlabs` add-on makes voiceovers, with word timings for spoken captions. Higgsfield's speech models give no word timings. Use them only when the user asks for Higgsfield's voice by name. List the result in `VO` in `timeline.js`, as `reference/speech.md` describes.

## Where its output goes

- **Files:** `assets/higgsfield/images/`, `clips/`, `sounds/` and `music/` in the video's folder, named `<name>-<n>` with a new number per result.
- **The record:** `assets/higgsfield/manifest.json`, one entry per file: the prompt, model, job id, credits and date, and the licence note for library sounds. `media.py list <video>` prints it.
- **Clips in a scene:** pictures in `assets/clips/<name>/` from `scripts/footage-frames.sh`, listed in `CLIPS` in `timeline.js`, shown with `footage()` from `components.js`.
- **Sounds and music in the score:** loaded with `scripts/synth/sounds.ts`.

## What Higgsfield does

- **`model: "auto"`** picks the default model for the job and names it in `adjustments`. On 2026-12-17 that was `nano_banana_3` for pictures and `seedance_2_5` for clips. Record the model it names, not "auto".
- **Pick other models with `models_explore`,** never from memory. `list` gives the shortlist with each model's purpose; `get` gives its sizes, lengths and settings.
- **Results come back as job ids.** `jobs_wait` returns each finished job's address and a file name. A failed job carries the reason in words: tell the user, and change the prompt before trying again.
- **Uploads go through a signed address.** `media_upload` gives an address, `curl -X PUT` sends the file, `media_confirm` makes it usable.
- **Library sound effects come from Epidemic Sound.** One download per sound per video. The download link expires after about a day (normal quality) or an hour (high).
