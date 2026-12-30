/* A small stand-in for a web page: only what the chat needs of elements. */
'use strict';
const text = x => typeof x === 'string' ? x : x.kids.map(text).join('');
const fits = (e, s) => s.startsWith('.') ? (' ' + (e.a.class || '') + ' ').includes(' ' + s.slice(1) + ' ') : s.startsWith('[aria-label=') ? e.a['aria-label'] === s.slice(13, -2) : e.tag === s;
function walk(e, f) { for (const k of e.kids) if (typeof k !== 'string') { f(k); walk(k, f); } }
function h(tag, about, ...kids) {
  const e = {
    tag, a: { ...about }, kids: [], up: null, style: {}, dataset: {}, value: (about || {}).value || '',
    append(...l) { for (const k of l.flat(9)) if (k !== null && k !== undefined && k !== false) { if (typeof k !== 'string') { k.remove(); k.up = e; } e.kids.push(typeof k === 'number' ? String(k) : k); } },
    remove() { if (e.up) e.up.kids.splice(e.up.kids.indexOf(e), 1); e.up = null; },
    put(l, at, cut) { for (const k of l) if (typeof k !== 'string') { k.remove(); k.up = e; } e.kids.splice(at, cut, ...l); },
    after(...l) { e.up.put(l, e.up.kids.indexOf(e) + 1, 0); },
    insertBefore(k, o) { k.remove(); e.put([k], o ? e.kids.indexOf(o) : e.kids.length, 0); },
    replaceWith(...l) { const up = e.up; if (up) { const at = up.kids.indexOf(e); e.up = null; up.kids.splice(at, 1); up.put(l, at, 0); } },
    replaceChildren(...l) { e.kids.slice().forEach(k => typeof k !== 'string' && (k.up = null)); e.kids.length = 0; e.append(...l); },
    setAttribute(k, v) { e.a[k] = v; }, focus() {}, blur() {}, addEventListener(k, f) { e.a['on' + k] = f; },
    classList: { add(k) { e.a.class = ((e.a.class || '') + ' ' + k).trim(); } },
    all(s) { const got = []; walk(e, k => { if (fits(k, s)) got.push(k); }); return got; },
    querySelector(s) { return e.all(s)[0] || null; },
    get lastChild() { return e.kids[e.kids.length - 1]; }, get childNodes() { return e.kids; }, get isConnected() { return e.root || !!(e.up && e.up.isConnected); }, get textContent() { return text(e); }, set textContent(s) { e.replaceChildren(s); },
  };
  e.append(...kids); return e;
}
module.exports = { h, text };
