/* What may go to an online AI: the same rules as on the PC (AgentCore/stays_here.py and
 * clinical_fact_guard.py), with the words and patterns that tools/phone_rules.py writes into rules.js.
 * It can miss somebody whose whole name is ordinary words, so it is never the only protection:
 * the chat says that it is online, and only what the person typed or attached is ever sent. */
(function (root) {
'use strict';
const R = root.JarvisRules;
if (!R) { root.JarvisGate = { ready: false, why: () => 'patient', fact: () => true, saysFact: () => true, health: () => true }; if (typeof module !== 'undefined') module.exports = root.JarvisGate; return; }
const re = (s, f) => new RegExp(s, f || 'u'), all = l => l.map(s => re(s));
const always = all(R.always), near = all(R.near), strong = all(R.strong), [illness, body, script, ofSomebody, specific, ambiguous1, suffix, cues, number, units] = ['illness', 'body', 'script', 'ofSomebody', 'specific', 'ambiguous', 'suffix', 'cues', 'number', 'units'].map(k => re(R[k]));
const medicalWord = re('^(?:' + R.medicalWord + ')$'), town = re(R.town, 'gu'), terms = re(R.terms, 'giu'), ambiguous = re(R.ambiguous, 'gu');
const known = new Set(R.known.split(' ')), health = new Set(R.health.split('|')), knownScript = new Set(R.knownScript), ending = new Set(R.everydayEnding);
const W = '[\\p{L}\\p{N}_]', EDGE = `(?:(?<=${W})(?!${W})|(?<!${W})(?=${W}))`, xray = re(`${EDGE}x[- ]?rays?${EDGE}`, 'gu'), own = re(`'s${EDGE}`, 'gu'), word = /(?:\p{L}|[\u0900-\u0DFF])+/gu;
const plain = t => String(t || '').toLowerCase().replace(/’/g, "'").split(/\s+/).filter(Boolean).join(' ');
const split = t => t.replace(xray, 'scan').replace(own, '').match(word) || [];
function medical(t) {
  if (illness.test(t) || script.test(t) || specific.test(t)) return true;
  for (const m of t.matchAll(terms)) if (R.weights[m[1].toLowerCase()]) return true;
  if (ofSomebody.test(t)) return true;
  const w = split(t);
  if (w.some(x => medicalWord.test(x) && !ending.has(x))) return true;
  for (let n = 1; n < 7; n++) for (let i = 0; i + n <= w.length; i++) if (health.has(w.slice(i, i + n).join(' '))) return true;
  return false;
}
const unknown = t => split(t.replace(town, ' ')).some(w => [...w].length > 1 && !known.has(w) && !knownScript.has(w) && !script.test(w) && !medicalWord.test(w));
/* 'patient' when these words may not leave the phone, or '' */
function why(text) {
  const t = plain(text);
  if (!t) return '';
  if (always.some(p => p.test(t))) return 'patient';
  const m = medical(t);
  if (m && unknown(t)) return 'patient';
  return (m || body.test(t)) && near.some(p => p.test(t)) ? 'patient' : '';
}
/* a question for a medical fact: a dose, a treatment, a normal value */
function fact(text) {
  const t = plain(text);
  if (!t) return false;
  if (strong.some(p => p.test(t)) || specific.test(t) || suffix.test(t)) return true;
  const a = t.match(ambiguous) || [];
  return a.length > 0 && (cues.test(t) || number.test(t) || new Set(a).size > 1);
}
/* a sentence of an answer that states one */
const saysFact = s => { const t = plain(s); return !!t && (units.test(t) || (/\p{Nd}/u.test(t) && fact(t))); };
root.JarvisGate = { ready: true, why, fact, saysFact, health: s => medical(plain(s)) };
if (typeof module !== 'undefined') module.exports = root.JarvisGate;
})(typeof window === 'undefined' ? globalThis : window);
