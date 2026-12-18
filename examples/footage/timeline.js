/**
 * The timing file for a footage edit. The cuts and the words come from edit.py, which writes
 * out/edit.js and out/edit-words.js from edit.json. Change the edit there, never here.
 * Everything else that has a time lives in this file: the title, and the music's beat grid.
 */
import {CUTS, EDIT} from './out/edit.js';
import {WORDS} from './out/edit-words.js';

export {CUTS, EDIT, WORDS};

export const TOTAL_SECONDS = EDIT.seconds;

/** The music's beat grid. A slow, soft bed sits under speech. */
export const BPM = 96;
export const BEAT = 60 / BPM;
export const BAR = BEAT * 4;

/**
 * The title card at the top, there from frame 0 to the end: frame 0 is the cover image on
 * social platforms, so the title must already be on it.
 */
export const TITLE = {lines: ['Where is CX', 'going in 2027?']};

/** How far the captions sit from the bottom, in px on a 1080 px wide frame. */
export const CAPTION_BOTTOM = 170;

/** Words whose coral highlight stays on after they are said, matched without punctuation and case. */
export const KEY_WORDS = ['2027', 'agentic', 'post-sale'];

/** Captions: how long a page stays after its last word when the next one is not due yet. */
export const CAPTION_HOLD = 0.6;

/** How early each word lights up. Recognised word times run a little late; reading feels right slightly ahead. */
export const CAPTION_LEAD = 0.08;
