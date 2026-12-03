# Add-on: voiceover with ElevenLabs

## What it adds

A generated voiceover. Claude writes each line, ElevenLabs reads it, and the add-on saves one audio file per line with the time of every word. The score mixes the voice in, and the page can light up each word as it is said.

## What it costs

Every take spends the user's ElevenLabs credits, about one credit per character of text. A 30-second script of six lines is about 450 characters, so about 450 credits per take. The user pays with their own ElevenLabs plan.

## Is it ready?

Claude checks the two ways in, in this order:

1. **The API key:** `python3 <skill>/addons/voice-elevenlabs/voice.py check`. It prints the plan and the credits left, or how to set the key.
2. **The ElevenLabs connector:** the session has tools named `mcp__elevenlabs__…`, such as `creative_generate_speech`.

If neither is there, the add-on is not set up. Say so, point to the setup below, and offer the free ways in `reference/speech.md`.

## Set it up

Either way works. The script is the default, because it runs the same way every time and enforces the spending rules.

**With an API key** (checked 2026-12-03):

1. Create a key at https://elevenlabs.io/app/settings/api-keys.
2. Add it to your shell profile (`~/.zshrc` on a Mac), then open a new terminal:

   ```sh
   export ELEVENLABS_API_KEY=<your key>
   ```

3. Run the check above. Never put the key in a project file or paste it into the chat.

**With the ElevenLabs connector:** in Claude Code, `claude mcp add --transport http elevenlabs https://api.elevenlabs.io/v1/mcp`, then sign in through `/mcp`.

## How to use it

### Spending rules

These rules hold whichever way is used. They exist because a generation spends credits the moment it starts.

1. **Sample first.** Generate one or two lines before the rest: the lines with tricky words (acronyms, brand names, numbers, product names). The user listens and approves the sample before anything else runs.
2. **One take per line.** Never two takes up front. A second take only when the user asks for one.
3. **Never a full set up front.** Generate the remaining lines only after the sample passes.
4. **Never call again to retry.** A second call is a second charge. With the connector, poll the run's status until it finishes.
5. **Price it first.** `voice.py estimate lines.json` costs nothing. Say the cost before generating.

### Steps

1. **Write `lines.json`** in the video's folder, from `lines.example.json`. Each line has `say`, the text the voice reads, and `show`, the text the screen shows. Pronunciation fixes go in `say` only (`reference/speech.md`).
2. **Price it:** `python3 <skill>/addons/voice-elevenlabs/voice.py estimate lines.json`.
3. **Generate the sample:** `voice.py generate lines.json --only hook`. The user listens.
4. **Generate the rest** once the sample passes: `voice.py generate lines.json --only close`, or `--all` when nothing is generated yet. It prints each file's length and the credits really used.
5. **Time the video to the voice,** as `reference/speech.md` describes: copy each length into `VO` in `timeline.js`, then rebuild.

**With the connector instead of the script:** call `creative_create_flow` once and pass its `flow_id` to every call, so all takes sit on one canvas. Set `generations_count: 1` on every `creative_generate_speech` call; the tool's default is 2. Download the `content_url` exactly as returned: it is signed, and encoding it again breaks it. Save the `words` from `creative_get_flow_run_status` as JSON, then bring the take into the same layout: `voice.py import lines.json hook take.mp3 words.json`.

## Where its output goes

- **Audio:** `assets/vo/<line>-<n>.mp3`, a new number per take, so a browser never plays an old take from its cache.
- **Word timings:** `assets/vo/words.json` (the caption format in `reference/speech.md`) and `assets/vo/words.js`, which the page imports for `spokenLine` in `components.js`. Each line keeps the timings of its latest take.
- **In the score:** list each line in `VO` in `timeline.js`. `scripts/synth/voice.ts` does the rest. The finished video plays on any computer, with or without this add-on.

## What ElevenLabs does

- **Model:** `eleven_v4` by default. It takes delivery tags in square brackets, such as `[quickly]`, `[warmly]` or `[pause]`. It has no speed setting.
- **Pace:** a `[quickly]` tag at the start of each line made a calm voice 15 to 20% faster. That pace suits a 30-second social video better.
- **Older models** (`eleven_multilingual_v2`, `eleven_flash_v2_5`) take a speed setting from 0.7 to 1.2 in `voice_settings`. They take no tags and sound less natural.
- **Acronyms read with hyphens** ("B-F-C-M") came out slow and robotic, one letter at a time. Plain letters or IPA between slashes read in about half a second. Test it in the sample.
- **The first word after a tag gets a late time.** The alignment put it up to 0.4 s after the voice started. `voice.py` measures where the sound really starts and moves the first word there.
- **Files start and end on the voice.** No silence trimming needed.

## Voices

Pick a voice from this list, from the user, or from `creative_list_voices`. Never from memory.

| Voice | Id | Sounds like |
|---|---|---|
| Eryn | `DXFkLCBUTmvXpp2QwZjA` | Warm, calm American woman, middle-aged. Clear and neutral, made for assistants and support lines. A little slow for an ad without `[quickly]`. |
| Jack John | `7EzWGsX10sAS4c9m9cPf` | American man in his early 30s, a natural support agent. Confident and friendly. Good with numbers, codes and emails. |
| Josh | `ZoiZ8fuDWInAcwPXaVeq` | Young American man, casual and friendly, made for conversation. |
| Carol | `5u41aNhyCU6hXOcjPPv0` | Older American woman, slight Midwestern accent. Warm and trustworthy. |
| Joseff Sweet | `QF9HJC7XWnue5c9W3LkY` | Young American man, soft-spoken and soothing. |
| Amy | `OZxMHsGaBmV5pjMIDIn0` | American woman in her 30s, down to earth and conversational. |
