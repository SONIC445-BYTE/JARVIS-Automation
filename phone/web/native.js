/* The bridge to the phone. In the app `window.Android` does the work (phone/android);
 * in a browser the same page runs with a stand-in, so it can be looked at and tested. */
(function (root) {
'use strict';
const waiting = {}, heard = {};
let next = 1;
const phone = root.Android;
const Native = {
  real: !!phone,
  /* one job for the phone; the promise fails with a short code such as "no_permission" */
  call(name, args) {
    return new Promise((ok, no) => {
      const id = next++; waiting[id] = [ok, no];
      if (phone) phone.call(id, name, JSON.stringify(args || {}));
      else Promise.resolve().then(() => stand(name, args || {})).then(r => Native.done(id, true, r === undefined ? null : r), e => Native.done(id, false, String(e && e.message || e)));
    });
  },
  done(id, ok, what) { const w = waiting[id]; delete waiting[id]; if (w) ok ? w[0](what) : w[1](new Error(what)); },
  on(name, f) { (heard[name] = heard[name] || []).push(f); },
  event(name, what) { (heard[name] || []).forEach(f => f(what)); }
};

// ------------------------------------------------------------------ the stand-in
let kept = {}; try { kept = JSON.parse(localStorage.getItem('jarvis') || '{}'); } catch (e) { /* a private window: nothing is kept */ }
const APPS = ['WhatsApp', 'YouTube', 'Chrome', 'Camera', 'Maps', 'Gallery', 'Calculator', 'Instagram', 'PhonePe', 'Settings', 'Spotify', 'Telegram'];
const PEOPLE = [['Rahul Das', '98300 00001'], ['Rahul Sen', '98300 00002'], ['Priya Ghosh', '98300 00003'], ['Maa', '98300 00004'], ['Papa', '98300 00005']];
let volume = 60, ear = null, pc = null;
const later = (ms, f) => setTimeout(f, ms);
const said = x => Native.event('pc', x);
const fake = {
  load: a => kept[a.key] === undefined ? null : kept[a.key],
  save: a => { kept[a.key] = a.value; try { localStorage.setItem('jarvis', JSON.stringify(kept)); } catch (e) { /* see above */ } },
  info: () => ({ version: '0.1', sdk: 0, demo: true, exact: true, notify: true, assistant: false }),
  listen: a => { const R = root.SpeechRecognition || root.webkitSpeechRecognition; if (!R) throw new Error('no_ear'); return new Promise((ok, no) => { ear = new R(); ear.lang = a.lang; ear.interimResults = true; let last = ''; ear.onresult = e => { last = Array.from(e.results).map(r => r[0].transcript).join(' '); Native.event('partial', last); }; ear.onerror = e => no(new Error(e.error === 'not-allowed' ? 'no_permission' : e.error === 'no-speech' ? 'nothing' : 'no_ear')); ear.onend = () => last ? ok(last) : no(new Error('nothing')); ear.start(); }); },
  stopListening: () => { if (ear) ear.stop(); },
  speak: a => new Promise(ok => { if (!root.speechSynthesis) return ok(); speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(a.text); u.lang = a.lang; u.onend = u.onerror = () => ok(); speechSynthesis.speak(u); later(12000, ok); }),
  hush: () => { if (root.speechSynthesis) speechSynthesis.cancel(); },
  apps: () => APPS.map(x => ({ label: x, id: x })), launch: () => {}, web: a => { root.open(a.url, '_blank', 'noopener'); },
  contacts: () => PEOPLE.map(([name, number]) => ({ name, number })), dial: () => {}, message: () => {},
  alarm: () => {}, timer: () => {}, clock: () => {}, remind: () => {}, forgetReminder: () => {}, torch: () => {}, camera: () => {}, settings: () => {}, ask: () => true,
  volume: a => { if (a.to !== undefined) volume = a.to; if (a.by) volume = Math.max(0, Math.min(100, volume + a.by * 15)); return volume; }, battery: () => ({ percent: 82, charging: false }),
  assistant: () => {}, widget: () => {}, exact: () => {}, unlock: () => true, erase: () => { kept = {}; try { localStorage.removeItem('jarvis'); } catch (e) { /* nothing kept */ } },
  pcPair: a => new Promise((ok, no) => later(900, () => /^0+$/.test(a.code) ? no(new Error('wrong')) : (pc = 'WARD-PC', ok({ pc })))),
  pcOpen: () => { pc = 'WARD-PC'; later(300, () => said({ state: { mood: 'sleep', text: '' } })); return { pc }; },
  pcClose: () => {}, pcForget: () => { pc = null; },
  pcSend: a => {
    if (a.order) { said({ state: { mood: 'work', text: a.order } }); later(1500, () => { if (/close|volume|remind/.test(a.order)) said({ ask: { id: 'q1', text: `Do this at the PC: ${a.order}?` } }); else { said({ done: { ok: true, text: a.order } }); said({ state: { mood: 'sleep', text: '' } }); } }); }
    if (a.answer) { said({ ask: null }); said({ done: { ok: a.answer.yes, text: a.answer.yes ? 'Done.' : 'Okay, I didn’t do it.' } }); said({ state: { mood: 'sleep', text: '' } }); }
    if (a.stop) { said({ ask: null }); said({ done: { ok: false, text: 'Stopped from your phone.' } }); said({ state: { mood: 'sleep', text: '' } }); }
    if (a.control === 'start') later(500, () => said({ picture: { data: drawn(''), w: 1000, h: 640 } }));
    if (a.tap) said({ picture: { data: drawn(a.tap), w: 1000, h: 640 } });
  }
};
function drawn(tap) {  // a sample window with a sample check, nobody's real page
  const c = document.createElement('canvas'); c.width = 1000; c.height = 640; const g = c.getContext('2d');
  g.fillStyle = '#eef1f6'; g.fillRect(0, 0, 1000, 640); g.fillStyle = '#d5dbe6'; g.fillRect(0, 0, 1000, 60); g.fillStyle = '#fff'; g.fillRect(90, 14, 620, 34);
  g.fillStyle = '#3a4256'; g.font = '20px sans-serif'; g.fillText('sample-website.example', 106, 38); g.font = 'bold 34px sans-serif'; g.fillText('One more step', 330, 220); g.font = '22px sans-serif'; g.fillText('Please show that you are a person.', 330, 262);
  g.fillStyle = '#fff'; g.fillRect(330, 300, 360, 84); g.strokeStyle = '#8892a8'; g.lineWidth = 2; g.strokeRect(330, 300, 360, 84); g.strokeRect(356, 326, 32, 32); g.fillStyle = '#3a4256'; g.fillText('I’m not a robot', 410, 350);
  if (tap && tap[0] > .33 && tap[0] < .69 && tap[1] > .46 && tap[1] < .61) { g.strokeStyle = '#1a9b5c'; g.lineWidth = 6; g.beginPath(); g.moveTo(360, 342); g.lineTo(370, 353); g.lineTo(386, 328); g.stroke(); }
  return c.toDataURL('image/jpeg', .8);
}
function stand(name, args) { if (!fake[name]) throw new Error('no_' + name); return fake[name](args); }
root.JarvisNative = Native;
})(window);
