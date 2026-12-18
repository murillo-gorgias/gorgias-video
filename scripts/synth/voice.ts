/**
 * A voiceover in the score: load the lines, clean them, duck the music under them, and set the
 * voice against the ducked music. Works with any voice file ffmpeg can read: a recording, the
 * Mac's `say` placeholder, or a generated voice from an add-on.
 *
 * A video's timing file lists its lines as `VO = {name: {file, start, seconds}}`. An empty `VO`
 * means no voice, and every function here then does nothing, so a score can always call them.
 *
 *   const lines = voiceLines(VO);
 *   const voice = loadVoice(lines, HERE, LEN);               // null when there are no lines
 *   S.multiply(musicIn, duckCurve(lines, LEN, VOICE.duck));  // the music steps aside
 *   const voiceIn = levelVoice(voice, S.lufs(musicIn));      // set over the ducked music
 *
 * Needs ffmpeg on the PATH to decode the files.
 */
import {execFileSync} from 'node:child_process';
import {isAbsolute, join} from 'node:path';
import {SR, type Stereo} from './dsp.ts';
import * as S from './studio.ts';

/** A stretch of speech: when it starts and how long it runs. */
export type Span = {readonly start: number; readonly seconds: number};

/** One spoken line: its file (relative to the project), when it starts and how long it runs. */
export type VoiceLine = Span & {readonly file: string};

/** A word with its times, in the caption format (reference/speech.md). */
export type Word = {readonly text: string; readonly startMs: number; readonly endMs: number};

/**
 * How the voice sits in the mix. Measured on finished videos:
 * - `overMusic`: LU the voice sits above the ducked music. 6 keeps every word clear.
 * - `duck`: how far the music drops under a line, in dB. `uiDuck`: the interface sounds' drop.
 * - `attack` and `release`: seconds the duck takes to go down before a line and come back after.
 * - `target`: the master loudness with a voice. −13.5 LUFS leaves the limiter about 1 dB of work
 *   on the voice; music alone masters at −12.4.
 */
export const VOICE = {overMusic: 6, duck: -8, uiDuck: -3, attack: 0.08, release: 0.35, target: -13.5} as const;

/** The lines of a `VO` table, in time order. */
export const voiceLines = (vo: Readonly<Record<string, VoiceLine>>): VoiceLine[] =>
  Object.values(vo).slice().sort((a, b) => a.start - b.start);

/** Decode an audio file to mono samples at the synth's rate. Stops with a plain message if it fails. */
export const readMono = (file: string): Float32Array => {
  try {
    const out = execFileSync('ffmpeg', ['-v', 'error', '-i', file, '-f', 'f32le', '-ac', '1', '-ar', String(SR), '-'], {maxBuffer: 1 << 28});
    return new Float32Array(out.buffer.slice(out.byteOffset, out.byteOffset + out.length));
  } catch (error: unknown) {
    const why = error instanceof Error ? error.message.split('\n')[0] : String(error);
    throw new Error(`Could not read the voice file ${file}. Check the path in VO in timeline.js. (${why})`);
  }
};

/**
 * Place every line on a voice bus and clean it: a low cut, a little mud out, a little presence in,
 * gentle compression. Returns null when there are no lines.
 */
export const loadVoice = (lines: readonly VoiceLine[], projectDir: string, seconds: number): Stereo | null => {
  if (lines.length === 0) return null;
  const voice = S.stereo(seconds);
  for (const line of lines) {
    const file = isAbsolute(line.file) ? line.file : join(projectDir, line.file);
    S.place(voice, readMono(file), line.start, 1, 0);
  }
  cleanVoice(voice);
  return voice;
};

/** Clean a voice in place: a low cut, a little mud out, a little presence in, gentle compression. */
export const cleanVoice = (voice: Stereo): void => {
  S.eq(voice, () => [new S.Filter().hp(90), new S.Filter().peak(260, 1, -1.5), new S.Filter().peak(3800, 1, 1.5)]);
  S.compress(voice, {threshold: -22, ratio: 2.5, attack: 0.006, release: 0.1, knee: 6, makeup: 0});
};

/**
 * The stretches where someone speaks, from word timings: words closer than `gap` seconds join
 * one stretch. Use them with duckCurve when the voice is a recording, such as the sound of a
 * footage edit (`edit-words.json` from edit.py).
 */
export const speechSpans = (words: readonly Word[], gap = 0.4): Span[] => {
  const spans: Array<{start: number; end: number}> = [];
  for (const w of words) {
    const start = w.startMs / 1000;
    const end = w.endMs / 1000;
    const last = spans[spans.length - 1];
    if (last && start - last.end <= gap) spans[spans.length - 1] = {start: last.start, end: Math.max(last.end, end)};
    else spans.push({start, end});
  }
  return spans.map(({start, end}) => ({start, seconds: end - start}));
};

/** A gain curve that drops by `db` under every line, ramping down before it and back up after. All ones with no lines. */
export const duckCurve = (lines: readonly Span[], seconds: number, db: number): Float32Array => {
  const points: Array<[number, number]> = [[0, 1]];
  for (const {start, seconds: length} of lines) {
    points.push([Math.max(0, start - VOICE.attack), 1], [start, S.db(db)], [start + length, S.db(db)], [Math.min(seconds, start + length + VOICE.release), 1]);
  }
  points.push([seconds, 1]);
  return S.automation(Math.ceil(seconds * SR), points);
};

/**
 * Set the voice `VOICE.overMusic` LU above the ducked music. `bedLufs` is the music's loudness
 * before ducking. Returns a new buffer; the input is left as it was.
 */
export const levelVoice = (voice: Stereo, bedLufs: number): Stereo => {
  const out = S.copy(voice);
  S.scale(out, S.db(bedLufs + VOICE.duck + VOICE.overMusic - S.lufs(out)));
  return out;
};

/**
 * How hard the limiter works, under the voice and outside it: gain reduction per 50 ms block.
 * Aim for a median of about 1 dB under the voice. More squashes the words.
 */
export const limiterReport = (premix: Stereo, master: Stereo, driveDb: number, lines: readonly Span[]): string => {
  const drive = S.db(driveDb);
  const block = Math.round(0.05 * SR);
  const inVoice: number[] = [];
  const outside: number[] = [];
  for (let i = 0; i + block <= master.L.length; i += block) {
    let before = 0;
    let after = 0;
    for (let j = i; j < i + block; j++) {
      before = Math.max(before, Math.abs(premix.L[j] * drive), Math.abs(premix.R[j] * drive));
      after = Math.max(after, Math.abs(master.L[j]), Math.abs(master.R[j]));
    }
    if (before < 1e-4 || after < 1e-4) continue;
    const t = i / SR;
    const speaking = lines.some((l) => t >= l.start && t < l.start + l.seconds);
    (speaking ? inVoice : outside).push(20 * Math.log10(before / after));
  }
  const stat = (xs: readonly number[]): string => {
    if (xs.length === 0) return 'nothing measured';
    const sorted = [...xs].sort((x, y) => x - y);
    return `median ${sorted[Math.floor(sorted.length / 2)].toFixed(1)} dB, worst ${sorted[sorted.length - 1].toFixed(1)} dB`;
  };
  return `Limiter gain reduction: under the voice ${stat(inVoice)}; elsewhere ${stat(outside)}.`;
};
