/* An answer with lists, tables, bold and code, put on the page piece by piece as text: an answer from
 * the internet can never become HTML. `h` makes an element, `open` opens a link outside the app. */
(function (root) {
'use strict';
function inline(s, h, open) {
  const out = [], re = /(`+)([\s\S]+?)\1|\*\*([\s\S]+?)\*\*|__([\s\S]+?)__|\*([^*\s][^*\n]*?)\*|\[([^\]\n]+)\]\((https:\/\/[^\s)]+)\)|(https:\/\/[^\s<>()]+[^\s<>().,;:!?])/g;
  let at = 0, m;
  const link = (t, u) => h('button', { type: 'button', class: 'link', onclick: () => open(u) }, t);
  while ((m = re.exec(s))) {
    if (m.index > at) out.push(s.slice(at, m.index));
    at = m.index + m[0].length;
    if (m[2] !== undefined) out.push(h('code', {}, m[2])); else if (m[3] || m[4]) out.push(h('b', {}, inline(m[3] || m[4], h, open))); else if (m[5]) out.push(h('i', {}, m[5]));
    else if (m[7]) { let at = ''; try { at = new URL(m[7]).host.replace(/^www\./, ''); } catch (e) { at = '?'; } out.push(link(m[6], m[7])); if (!m[6].toLowerCase().includes(at.toLowerCase())) out.push(` (${at})`); }  // the words can say anything, so the place stands beside them
    else out.push( link(m[8].replace(/^https:\/\/(www\.)?/, '').slice(0, 60), m[8]));
  }
  if (at < s.length) out.push(s.slice(at));
  return out;
}
const cells = l => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
function rich(text, h, open) {
  const L = String(text).split('\n'), out = [], put = s => inline(s, h, open);
  let i = 0;
  while (i < L.length) {
    const l = L[i];
    if (!l.trim()) { i++; continue; }
    let m;
    if ((m = l.match(/^\s*(```+|~~~+)/))) { const code = []; i++; while (i < L.length && !L[i].trim().startsWith(m[1])) code.push(L[i++]); i++; out.push(h('pre', { tabindex: '0' }, h('code', {}, code.join('\n')))); continue; }
    if ((m = l.match(/^\s{0,3}(#{1,6})\s+(.*)/))) { out.push(h('h3', {}, put(m[2].replace(/\s#+$/, '')))); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { out.push(h('hr', {})); i++; continue; }
    if (/\|/.test(l) && i + 1 < L.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(L[i + 1])) {
      const head = cells(l), rows = []; i += 2; while (i < L.length && /\|/.test(L[i]) && L[i].trim()) rows.push(cells(L[i++]));
      out.push(h('div', { class: 'wide', tabindex: '0' }, h('table', {}, h('thead', {}, h('tr', {}, head.map(c => h('th', {}, put(c))))), h('tbody', {}, rows.map(r => h('tr', {}, head.map((_, k) => h('td', {}, put(r[k] || ''))))))))); continue;
    }
    if (/^\s*([-*+•]|\d{1,3}[.)])\s+/.test(l)) {
      const list = (deep) => {
        const first = L[i].match(/^(\s*)([-*+•]|(\d{1,3})[.)])\s+/), e = h(first[3] ? 'ol' : 'ul', first[3] && first[3] !== '1' ? { start: first[3] } : {});
        while (i < L.length) {
          const x = L[i].match(/^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)/);
          if (!x) { if (L[i].trim() && /^\s{2,}/.test(L[i]) && e.lastChild) { e.lastChild.append(' ', ...put(L[i].trim())); i++; continue; } if (!L[i].trim() && i + 1 < L.length && /^\s*([-*+•]|\d{1,3}[.)])\s+/.test(L[i + 1])) { i++; continue; } break; }
          if (x[1].length > deep + 1 && e.lastChild) { e.lastChild.append(list(x[1].length)); continue; }
          if (x[1].length < deep - 1 || /\d/.test(x[2]) !== !!first[3]) break;
          e.append(h('li', {}, put(x[3]))); i++;
        }
        return e;
      };
      out.push(list(l.match(/^\s*/)[0].length)); continue;
    }
    if (/^\s*>/.test(l)) { const q = []; while (i < L.length && /^\s*>/.test(L[i])) q.push(L[i++].replace(/^\s*>\s?/, '')); out.push(h('blockquote', {}, rich(q.join('\n'), h, open))); continue; }
    const p = [l.trim()]; i++;
    while (i < L.length && L[i].trim() && !/^\s*(```|~~~|#{1,6}\s|>|([-*+•]|\d{1,3}[.)])\s)/.test(L[i]) && !(/\|/.test(L[i]) && /^\s*\|?\s*:?-{2,}/.test(L[i + 1] || ''))) p.push(L[i++].trim());
    out.push(h('p', {}, p.flatMap((x, k) => k ? [h('br', {}), ...put(x)] : put(x))));
  }
  return out;
}
/* where the finished part of a growing text ends: behind an empty line that is in no code block and that no
 * list or table goes on after */
function settled(s) {
  let at = 0, fence = false, i = 0;
  while (i < s.length) {
    let e = s.indexOf('\n', i); if (e < 0) break;
    const l = s.slice(i, e);
    if (/^\s*(?:```|~~~)/.test(l)) fence = !fence;
    if (!fence && !l.trim() && /^(?:\*\*[^\s*]|(?![-*+•]\s|\d{1,3}[.)]?(?:\s|$)|[-*_]|\||[ \t]|\n)[\s\S])/.test(s.slice(e + 1))) at = e + 1;
    i = e + 1;
  }
  return at;
}
/* draws a growing answer into `box`: grow(text) as often as wanted */
function growing(box, h, open) {
  let at = 0, kept = 0;
  return text => {
    const to = Math.max(at, settled(text)), fresh = to > at ? rich(text.slice(at, to), h, open) : [];
    while (box.childNodes.length > kept) box.lastChild.remove();
    box.append(...fresh, ...rich(text.slice(to), h, open)); at = to; kept += fresh.length;
  };
}
/* the same as plain words, for reading aloud and for sharing */
const spoken = s => String(s).replace(/```[\s\S]*?(```|$)/g, ' ').replace(/^\s*\|?[\s:|-]{5,}$/gm, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/https:\/\/\S+/g, ' ').replace(/[*_`#>|]+/g, ' ').replace(/[ \t]+/g, ' ').trim();
root.JarvisRich = { rich, spoken, settled, growing };
if (typeof module !== 'undefined') module.exports = root.JarvisRich;
})(typeof window === 'undefined' ? globalThis : window);
