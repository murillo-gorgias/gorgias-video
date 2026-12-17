/**
 * Sound files in the score: a recorded effect, a sound from a library, or a track from an add-on.
 * The score stays the one place that mixes and masters, so a file goes on a bus like any synth
 * sound and gets the same ducking, levels and limiter.
 *
 *   const whoosh = readStereo(join(HERE, 'assets/sfx/whoosh.mp3'));
 *   S.placeStereo(fx, whoosh, SCENES.product.start - 0.2, S.db(-6));
 *
 *   const track = readStereo(join(HERE, 'assets/music/track.mp3'));
 *   const music = fitTo(track, TOTAL_SECONDS, 1.5);   // cut to length with a 1.5 s fade out
 *
 * Needs ffmpeg on the PATH to decode the files.
 */
import {execFileSync} from 'node:child_process';
import {SR, type Stereo} from './dsp.ts';

/** Decode any audio file ffmpeg can read to stereo at the synth's rate. Stops with a plain message if it fails. */
export const readStereo = (file: string): Stereo => {
  let out: Buffer;
  try {
    out = execFileSync('ffmpeg', ['-v', 'error', '-i', file, '-f', 'f32le', '-ac', '2', '-ar', String(SR), '-'], {maxBuffer: 1 << 29});
  } catch (error: unknown) {
    const why = error instanceof Error ? error.message.split('\n')[0] : String(error);
    throw new Error(`Could not read the sound file ${file}. Check the path in the score. (${why})`);
  }
  const both = new Float32Array(out.buffer.slice(out.byteOffset, out.byteOffset + out.length));
  const frames = Math.floor(both.length / 2);
  const L = new Float32Array(frames);
  const R = new Float32Array(frames);
  for (let i = 0; i < frames; i++) {
    L[i] = both[2 * i];
    R[i] = both[2 * i + 1];
  }
  return {L, R};
};

/**
 * A new buffer exactly `seconds` long: the sound cut or padded with silence, with a fade out
 * over its last `fadeOut` seconds so a cut never clicks. The input is left as it was.
 */
export const fitTo = (sound: Stereo, seconds: number, fadeOut = 0): Stereo => {
  const n = Math.ceil(seconds * SR);
  const L = new Float32Array(n);
  const R = new Float32Array(n);
  L.set(sound.L.subarray(0, Math.min(n, sound.L.length)));
  R.set(sound.R.subarray(0, Math.min(n, sound.R.length)));
  const fade = Math.min(n, Math.round(fadeOut * SR));
  for (let i = 0; i < fade; i++) {
    const g = Math.cos((i / fade) * Math.PI * 0.5);
    L[n - fade + i] *= g;
    R[n - fade + i] *= g;
  }
  return {L, R};
};

/** The sound's length in seconds. */
export const lengthOf = (sound: Stereo): number => sound.L.length / SR;
