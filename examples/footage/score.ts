/**
 * The score for a footage edit: the edit's own sound (the speech), a soft music bed under it,
 * and the master. Run after edit.py, since it reads out/edit-sound.wav and out/edit-words.js.
 *
 *   node --experimental-strip-types score.ts
 *
 * Writes into out/:
 *   dialogue.wav  the edit's sound, cleaned and levelled
 *   music.wav     the bed, before ducking
 *   mix.wav       both, mastered to −13.5 LUFS with peaks at −4.7 dB, so the MP4 stays under −1 dBTP
 *
 * The bed: 96 BPM, warm pad chords, a soft kick and hats, a sub. It ducks 8 dB wherever someone
 * speaks (the stretches come from the word timings) and the speech sits 6 LU over it.
 * Change the chords in PROG, the levels in MIX. No bed at all: set MIX.music to 0.
 */
import {mkdirSync} from 'node:fs';
import {homedir} from 'node:os';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {BAR, BEAT, TOTAL_SECONDS, WORDS} from './timeline.js';

/** Where the gorgias-video skill lives. Override with GORGIAS_VIDEO_SKILL=/path/to/gorgias-video. */
const SKILL = process.env.GORGIAS_VIDEO_SKILL ?? join(homedir(), '.claude', 'skills', 'gorgias-video');
const SYNTH = join(SKILL, 'scripts', 'synth');
const {writeWav} = await import(join(SYNTH, 'dsp.ts'));
const S = await import(join(SYNTH, 'studio.ts'));
const V = await import(join(SYNTH, 'modern.ts'));
const VX = await import(join(SYNTH, 'voice.ts'));
const SND = await import(join(SYNTH, 'sounds.ts'));

type Stereo = {readonly L: Float32Array; readonly R: Float32Array};

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, 'out');
mkdirSync(OUT, {recursive: true});
const LEN = TOTAL_SECONDS;

/** Levels of the bed's parts, and of the bed against the speech (0 turns the bed off). */
const MIX = {music: 1, pad: 0.9, sub: 0.5, kick: 0.55, hat: 0.18};

/** One chord per bar, looped: pad voicing and sub note (MIDI). F, Dm, Bb, C. */
const PROG = [
  {pad: [53, 57, 60, 64, 67], root: 29},
  {pad: [50, 57, 60, 62, 65], root: 26},
  {pad: [50, 53, 58, 62, 65], root: 34},
  {pad: [48, 55, 60, 64, 67], root: 36},
];

/* ───────── The bed ───────── */

const pads = S.stereo(LEN);
const low = S.stereo(LEN);
const drums = S.stereo(LEN);
const kicks: number[] = [];
const bars = Math.ceil(LEN / BAR);
for (let b = 0; b < bars; b++) {
  const at = b * BAR;
  const chord = PROG[b % PROG.length];
  S.placeStereo(pads, V.warmPad(chord.pad, BAR + 0.3, {attack: 0.6, release: 1.2, cutoff: 1800, seed: 21 + b}), at);
  S.place(low, V.sub(chord.root + 12, BAR * 0.95), at, 1, 0);
  for (const beat of [0, 2.5]) {
    S.place(drums, V.lofiKick(5, {tail: 3, punch: 0.8}), at + beat * BEAT, MIX.kick, 0);
    kicks.push(at + beat * BEAT);
  }
  for (let e = 0; e < 8; e++) S.place(drums, V.softHat(40 + b * 8 + e), at + e * BEAT / 2 + (e % 2 ? 0.015 : 0), MIX.hat * (e % 2 ? 0.7 : 1), 0.2);
}
S.multiply(pads, S.pump(pads.L.length, kicks, 0.25, 0.3));
S.width(pads, 1.3);
const music = S.stereo(LEN);
S.sum(music, pads, MIX.pad);
S.sum(music, low, MIX.sub);
S.sum(music, drums, 1);
V.monoBass(music, 140);
S.eq(music, () => [new S.Filter().hp(30), new S.Filter().peak(2500, 0.8, -2)]);
// Fade in over a beat, out over the last bar.
S.multiply(music, S.automation(music.L.length, [[0, 0], [BEAT, 1], [LEN - BAR, 1], [LEN, 0]]));

/* ───────── The speech ───────── */

const dialogue = SND.fitTo(SND.readStereo(join(OUT, 'edit-sound.wav')), LEN);
VX.cleanVoice(dialogue);
const spans = VX.speechSpans(WORDS);

const scaled = (b: Stereo, peak: number): Stereo => {
  S.scale(b, S.db(peak - S.peakDb(b)));
  return b;
};
writeWav(join(OUT, 'music.wav'), scaled(S.copy(music), -4.4));

/* ───────── Mix and master ───────── */

const TARGET = Number(process.env.TARGET ?? VX.VOICE.target);
const CEILING = Number(process.env.CEILING ?? -4.7);
const musicIn = scaled(S.copy(music), -6);
S.scale(musicIn, MIX.music);
const bedLufs = MIX.music > 0 ? S.lufs(musicIn) : -40;
S.multiply(musicIn, VX.duckCurve(spans, LEN, VX.VOICE.duck));
const voiceIn = VX.levelVoice(dialogue, bedLufs);
writeWav(join(OUT, 'dialogue.wav'), voiceIn);

const premix = S.stereo(LEN);
S.sum(premix, musicIn, 1);
S.sum(premix, voiceIn, 1);
S.compress(premix, {threshold: -12, ratio: 1.5, attack: 0.02, release: 0.2, knee: 6});

/** Drive the premix into the limiter; search for the drive that hits the loudness target. */
const masterAt = (driveDb: number): Stereo => {
  const m = S.copy(premix);
  S.scale(m, S.db(driveDb));
  S.limit(m, CEILING, {lookahead: 0.005, release: 0.06});
  return m;
};
let lo = -6;
let hi = 18;
let best = masterAt(0);
for (let i = 0; i < 12; i++) {
  const mid = (lo + hi) / 2;
  const m = masterAt(mid);
  if (S.lufs(m) < TARGET) lo = mid;
  else hi = mid;
  best = m;
}
writeWav(join(OUT, 'mix.wav'), best);
process.stdout.write(`${VX.limiterReport(premix, best, (lo + hi) / 2, spans)}\n`);
process.stdout.write(`Wrote out/dialogue.wav, out/music.wav, out/mix.wav. Mix: ${S.lufs(best).toFixed(2)} LUFS, peak ${S.peakDb(best).toFixed(2)} dBFS, drive ${((lo + hi) / 2).toFixed(2)} dB.\n`);
