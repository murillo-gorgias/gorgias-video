/**
 * The graphics layer for a footage edit: a title card and captions that follow the voice.
 * The page is transparent. Capture it with --transparent and lay it over out/edit.mp4 with
 * assemble.sh --under. The preview shows the footage behind it (VIDEO.backdrop).
 */
import {CAPTION_BOTTOM, CAPTION_HOLD, CAPTION_LEAD, EDIT, KEY_WORDS, TITLE, WORDS} from './timeline.js';

Object.assign(window.VIDEO, {width: EDIT.width, height: EDIT.height, fps: EDIT.fps, frames: EDIT.frames});

const W = EDIT.width;
const H = EDIT.height;
const SCALE = W / 1080;
const COLOR = {paper: 'rgba(252, 250, 248, 0.92)', line: 'rgba(27, 26, 25, 0.08)', ink: '#1B1A19', white: '#FFFFFF', coral: '#FB6B4B'};
const FONT = {display: '"Feature Deck", Georgia, serif', sans: '"Inter Variable", Inter, system-ui, sans-serif'};

const css = (el, style) => {
  for (const [k, v] of Object.entries(style)) el.style[k] = typeof v === 'number' && !['opacity', 'zIndex', 'fontWeight', 'lineHeight'].includes(k) ? `${v}px` : v;
  return el;
};
const h = (tag, style = {}, text = '') => {
  const el = css(document.createElement(tag), style);
  if (text) el.textContent = text;
  return el;
};

/* ───────── Title card ───────── */

const title = h('div', {
  position: 'absolute', left: '50%', top: 100 * SCALE, transform: 'translateX(-50%)',
  padding: `${28 * SCALE}px ${44 * SCALE}px`, borderRadius: 22 * SCALE, background: COLOR.paper,
  boxShadow: `0 0 0 1px ${COLOR.line}, 0 ${12 * SCALE}px ${40 * SCALE}px rgba(0,0,0,0.12)`,
  fontFamily: FONT.display, fontSize: 84 * SCALE, lineHeight: 1.02, color: COLOR.ink, textAlign: 'center', whiteSpace: 'nowrap',
});
TITLE.lines.forEach((line) => title.append(h('div', {}, line)));

/* ───────── Captions ───────── */

const bare = (text) => text.toLowerCase().replace(/[^\w'-]+/g, '');
const KEYS = new Set(KEY_WORDS.map(bare));

/** Caption pages: the words between page breaks, with when the page shows. */
const pages = [];
let current = [];
for (const w of WORDS) {
  current.push(w);
  if (w.pageBreakAfter) {
    pages.push(current);
    current = [];
  }
}
if (current.length) pages.push(current);

const captionBox = h('div', {
  position: 'absolute', left: 80 * SCALE, right: 80 * SCALE, bottom: CAPTION_BOTTOM * SCALE, textAlign: 'center',
  fontFamily: FONT.sans, fontWeight: 600, fontSize: 52 * SCALE, lineHeight: 1.3, color: COLOR.white,
  textShadow: `0 ${2 * SCALE}px ${14 * SCALE}px rgba(0,0,0,0.55)`,
});
const pageEls = pages.map((words, p) => {
  const el = h('div', {display: 'none'});
  const spans = words.map((w, i) => {
    const span = h('span', {padding: `0 ${8 * SCALE}px`, borderRadius: 10 * SCALE, boxDecorationBreak: 'clone'}, w.text);
    el.append(span);
    if (i < words.length - 1) el.append(document.createTextNode(' '));
    return span;
  });
  const start = words[0].startMs / 1000;
  const next = pages[p + 1] ? pages[p + 1][0].startMs / 1000 : Infinity;
  const end = Math.min(next, words[words.length - 1].endMs / 1000 + CAPTION_HOLD);
  return {el, spans, words, start, end};
});
pageEls.forEach((p) => captionBox.append(p.el));

document.body.append(title, captionBox);

window.video.onFrame((frame, seconds) => {
  for (const page of pageEls) {
    const showing = seconds >= page.start && seconds < page.end;
    page.el.style.display = showing ? '' : 'none';
    if (!showing) continue;
    const t = seconds + CAPTION_LEAD;
    page.words.forEach((w, i) => {
      const saying = t >= w.startMs / 1000 && t < w.endMs / 1000;
      const keyDone = KEYS.has(bare(w.text)) && t >= w.startMs / 1000;
      css(page.spans[i], {background: saying || keyDone ? COLOR.coral : 'transparent'});
    });
  }
});
