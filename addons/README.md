# Add-ons

Add-ons are optional capabilities that need a paid service the user brings. The skill makes complete videos without any of them. Each add-on adds one capability on top, such as a generated voiceover.

The user who runs the skill pays for an add-on's service, with their own account. Nobody needs an add-on to use the skill.

## The add-ons

| Add-on | What it adds | Service it needs | Without it |
|---|---|---|---|
| [`voice-elevenlabs/`](voice-elevenlabs/ADDON.md) | A generated voiceover: one file per line, with word timings for words that light up as they are said | ElevenLabs: an API key, or the ElevenLabs connector in Claude | Record a voice, or use the Mac's `say` placeholder (`reference/speech.md`) |
| [`media-higgsfield/`](media-higgsfield/ADDON.md) | Generated pictures and footage, fixes to the video's own assets (sharper, background removed, another format), sound effects, and a music track when asked for outright | Higgsfield: an account with credits and the Higgsfield connector in Claude | Draw it in code, use your own photos and recordings, and keep the code-made score (`reference/sound.md`) |

## When Claude offers an add-on

- **Never by default.** Build every video with the core skill unless the user asks for something an add-on covers.
- **When the user asks for it,** for example "add a voiceover", read the add-on's `ADDON.md` and run its readiness check.
- **If it is ready,** say what it will cost before spending anything, and follow the add-on's steps.
- **If it is not set up,** say so in one or two lines: what the add-on does, the service and account it needs, and the setup steps in its `ADDON.md`. Then offer the free way from the table above. Never set up an account, a key or a connector for the user.
- **Never handle the user's keys.** Keys live in the user's own shell profile or connector settings. Never ask for one in the chat, print it or write it into a file.

## How an add-on is built

Every add-on follows the same shape, so one can be added, moved or removed without touching the rest of the skill.

1. **One folder** in `addons/`, named by what it adds and the service: `voice-elevenlabs/`.
2. **`ADDON.md`** inside it, with these sections in this order:
   - **What it adds,** in two or three sentences.
   - **What it costs,** and who pays.
   - **Is it ready?** One command or one check Claude runs before using it.
   - **Set it up,** for the user to follow once per computer.
   - **How to use it,** step by step, with the spending rules.
   - **Where its output goes:** which core file or format the result plugs into.
3. **Its own scripts** in the same folder. Python standard library or Node only, with paths as arguments, like every script in `scripts/`.
4. **One row** in the table above.

## Rules that keep add-ons separate

- **The core never depends on an add-on.** No core file imports, calls or requires anything in `addons/`. The core may name this folder, and nothing deeper.
- **An add-on writes core formats.** Its output plugs into what the core already reads: audio files listed in `VO` in the timing file, word timings in the caption format of `reference/speech.md`. A video made with an add-on renders on a computer without it.
- **An add-on may use the core:** its scripts, its synth and its checks.
- **Craft stays in `reference/`.** How a voice should sound in a video is craft, true for any voice. It lives in `reference/speech.md`. An add-on's `ADDON.md` holds only what is specific to its service: setup, costs, its quirks.
- **Removing an add-on** means deleting its folder and its row. Nothing else breaks.
