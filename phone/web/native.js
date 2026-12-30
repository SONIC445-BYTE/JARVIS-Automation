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
let web = '', free = false;
const SITES = [['duckduckgo', 'Search', 'Results', [{ t: 'How clouds are made', u: 'https://duckduckgo.com/l/?uddg=https%3A%2F%2Fweather.example%2Fclouds&rut=1' }, { t: 'Warm air rises, cools down and its water turns into small drops.', u: 'https://duckduckgo.com/l/?uddg=https%3A%2F%2Fweather.example%2Fclouds&rut=2' }, { t: 'Kinds of clouds', u: 'https://duckduckgo.com/l/?uddg=https%3A%2F%2Fsky.example%2Fkinds&rut=1' }]],
  ['weather.example', 'How clouds are made', 'Warm air rises. High up it is cold, so the water in the air turns into small drops: a cloud. '.repeat(20), [{ t: 'Rain', u: 'https://weather.example/rain' }]], ['sky.example', 'Kinds of clouds', 'Cumulus, stratus and cirrus. '.repeat(30), [], true]];
let volume = 60, ear = null, pc = null, off = new Set();
const keys = {};
const later = (ms, f) => setTimeout(f, ms);
const said = x => Native.event('pc', x);
const fake = {
  load: a => kept[a.key] === undefined ? null : kept[a.key],
  save: a => { kept[a.key] = a.value; try { localStorage.setItem('jarvis', JSON.stringify(kept)); } catch (e) { /* see above */ } },
  info: () => ({ version: '0.5.1', build: 1, mayUpdate: true, byItself: true, sdk: 0, demo: true, ai: { ...keys }, exact: true, notify: true, assistant: false }),
  listen: a => { const R = root.SpeechRecognition || root.webkitSpeechRecognition; if (!R) throw new Error('no_ear'); return new Promise((ok, no) => { ear = new R(); ear.lang = a.lang; ear.interimResults = true; let last = ''; ear.onresult = e => { last = Array.from(e.results).map(r => r[0].transcript).join(' '); Native.event('partial', last); }; ear.onerror = e => no(new Error(e.error === 'not-allowed' ? 'no_permission' : e.error === 'no-speech' ? 'nothing' : 'no_ear')); ear.onend = () => last ? ok(last) : no(new Error('nothing')); ear.start(); }); },
  stopListening: () => { if (ear) ear.stop(); },
  speak: a => new Promise(ok => { if (!root.speechSynthesis) return ok(); speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(a.text); u.lang = a.lang; u.onend = u.onerror = () => ok(); speechSynthesis.speak(u); later(12000, ok); }),
  hush: () => { if (root.speechSynthesis) speechSynthesis.cancel(); },
  apps: () => APPS.map(x => ({ label: x, id: x })), launch: () => {}, web: a => { root.open(a.url, '_blank', 'noopener'); },
  contacts: () => PEOPLE.map(([name, number]) => ({ name, number })), dial: () => {}, message: () => {},
  alarm: () => {}, timer: () => {}, clock: () => {}, remind: () => {}, forgetReminder: () => {}, torch: () => {}, camera: () => {}, settings: () => {}, ask: () => true,
  volume: a => { if (a.to !== undefined) volume = a.to; if (a.by) volume = Math.max(0, Math.min(100, volume + a.by * 15)); return volume; }, battery: () => ({ percent: 82, charging: false }),
  chatSave: a => fake.save({ key: 'chat:' + a.id, value: a.value }), chatLoad: a => fake.load({ key: 'chat:' + a.id }), chatDrop: a => { delete kept['chat:' + a.id]; fake.save({ key: 'x', value: '' }); },
  copy: a => { if (navigator.clipboard) navigator.clipboard.writeText(a.text).catch(() => {}); }, share: () => {}, look: () => {},
  updateLook: () => root.JarvisUpdate || null, updateGo: async () => { if (root.JarvisUpdateFails) throw new Error(root.JarvisUpdateFails); for (let p = 0; p <= 100; p += 20) { Native.event('update', { part: p }); await new Promise(f => setTimeout(f, 120)); } return true; }, updateAllow: () => {}, updateByItself: () => {},
  buzz: () => {}, ready4you: () => {},
  working: () => {},
  /* a sample web: a page with results, two pages, one that asks whether you are human */
  site: a => {
    if (a.do === 'open') return new Promise(ok => later(900, () => { web = a.url; Native.event('site', { url: web, title: (SITES.find(y => web.includes(y[0])) || SITES[0])[1] }); ok({}); }));
    if (a.do === 'hands' && !a.on) free = true;
    if (a.do === 'close') { web = ''; free = false; }
    if (a.do === 'look') { const y = SITES.find(z => web.includes(z[0])) || SITES[0]; return { url: web, title: y[1], text: y[2], links: y[3] || [], human: !!y[4] && !free, login: false }; }
  },
  aiKey: a => { if (a.key && !/^[\x21-\x7e]{10,300}$/.test(a.key.trim())) throw new Error('bad_key'); keys[a.service] = !!a.key; },
  aiModels: a => ({ status: 200, text: JSON.stringify({ data: (a.service === 'google' ? ['models/gemini-flash-latest', 'models/gemini-3.8-flash', 'models/gemini-3.5-flash-lite'] : ['openai/gpt-oss-120b', 'openai/gpt-oss-20b']).map(id => ({ id })) }) }),
  aiAsk: a => new Promise(ok => {  // a sample answer; nothing is asked anywhere
    const all = JSON.parse(a.body), last = String((all.messages.slice(-1)[0] || {}).content), mine = String((all.messages.filter(m => m.role === 'user' && !/^(RESULTS|PAGE|NOT|The person)/.test(m.content)).pop() || {}).content), may = (all.tools || []).some(y => y.function.name === 'ask_person'), shown = !root.JarvisSample && !root.JarvisCalls && (/^RESULTS/.test(last) ? [{ name: 'open_page', args: { link: '1' } }] : /^PAGE, source \[1\]/.test(last) ? [{ name: 'open_page', args: { link: '2' } }] : /^The person (answered|skipped)/.test(last) || /\b(search|look up|find out|news|latest)\b/i.test(last) && !/^(PAGE|NOT)/.test(last) ? [may ? { name: 'ask_person', args: { questions: [{ question: 'How long should the answer be?', options: ['Short', 'With details'] }, { question: 'What is it for?', options: ['Studying', 'I am just curious', 'To explain it to somebody'] }] } } : { name: 'search_web', args: { query: mine.replace(/^.*?(search (the web )?for|look up|find out) /i, '').slice(0, 60) } }] : null);
    const words = (root.JarvisSample || /^(PAGE|NOT)/.test(last) && 'Warm air rises and cools down; its water turns into small drops, and that is a **cloud** [1]. There are three main kinds: cumulus, stratus and cirrus [2].\n\n*(A sample. In the app this is a real answer from real pages.)*' || 'This is a **sample answer**. In the app an online AI writes here.\n\n- It can use lists\n- and small tables\n\n| Step | What |\n|---|---|\n| 1 | Get a free key |\n| 2 | Paste it under More |').match(/\S+\s*/g); let i = 0;
    const line = x => Native.event('ai', { ask: a.ask, line: 'data: ' + JSON.stringify(x) });
    const calls = shown || root.JarvisCalls; root.JarvisCalls = null; let first = true;
    const go = () => {
      if (off.has(a.ask)) return ok({ status: 0, text: 'stopped' });
      if (calls && first) { first = false; line({ choices: [{ delta: { tool_calls: calls.map((k, index) => ({ index, id: 'c' + index, type: 'function', function: { name: k.name, arguments: JSON.stringify(k.args) } })) } }] }); }
      if (!calls && i < words.length) { const n = root.JarvisChunk || 1; line({ choices: [{ delta: { content: words.slice(i, i += n).join('') } }] }); return later(45 * n, go); }
      line({ choices: [{ delta: {}, finish_reason: calls ? 'tool_calls' : 'stop' }] }); line({ choices: [], usage: { prompt_tokens: 120, completion_tokens: i, total_tokens: 120 + i } }); ok({ status: 200, text: '' });
    };
    later(500, go);
  }), aiStop: a => { off.add(a.ask); },
  pick: a => a.what === 'pdf' ? [1, 2].map(page => ({ data: drawn(''), page, of: 2 })) : [{ data: drawn(''), page: 1, of: 1 }],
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
