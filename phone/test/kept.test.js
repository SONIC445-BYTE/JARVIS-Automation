/* Nothing gets lost in an update (owner, 30 Dec 2026: "nothing must be lost in new updates until instructed").
 * phone/KEPT.json lists what the app could do in the versions before. Whatever is missing now is wrong, unless the owner
 * himself said that it goes: then it moves to "gone" with his words and the date. New things are added with
 * node phone/test/kept.test.js add      (it never takes anything out). Needs rules.js: python tools/phone_rules.py */
const fs = require('fs'), path = require('path'), W = path.join(__dirname, '../web'), FILE = path.join(__dirname, '../KEPT.json');
const src = f => fs.readFileSync(path.join(W, f), 'utf8'), app = src('app.js');
const g = globalThis, every = setInterval; g.setInterval = (f, ms) => every(f, ms).unref(); g.requestAnimationFrame = f => { setImmediate(f); return 1; }; g.document = { querySelector: () => null };
for (const f of ['rules', 'gate', 'ask', 'rich', 'browse', 'chat']) require(`../web/${f}.js`);
const { h, text } = require('./page.js');
const part = (from, to) => app.slice(app.indexOf(from), app.indexOf(to, app.indexOf(from)));
/* the names in an object as it is written: every "name(", "async name(" and "name:" that isn't inside something else */
const names = s => {
  const got = []; let deep = -1, first = true;
  for (let i = s.indexOf('= {') + 2; i < s.length; i++) {
    const c = s[i];
    if (c === '/' && s[i + 1] === '/') { i = s.indexOf('\n', i); continue; } if (c === '/' && s[i + 1] === '*') { i = s.indexOf('*/', i) + 1; continue; }
    if (c === '/' && /[(,=:!&|?{;]\s*$/.test(s.slice(Math.max(0, i - 9), i))) { for (i++; s[i] !== '/' || s[i - 1] === '\\'; i++) if (s[i] === '[') while (s[++i] !== ']') if (s[i] === '\\') i++; continue; }
    if (c === "'" || c === '"' || c === '`') { for (i++; s[i] !== c; i++) if (s[i] === '\\') i++; else if (c === '`' && s[i] === '$' && s[i + 1] === '{') { let d = 0; for (; ; i++) { if (s[i] === '{') d++; if (s[i] === '}' && !--d) break; } } continue; }
    if ('{(['.includes(c)) { deep++; if (deep === 0) { first = true; continue; } } else if ('})]'.includes(c)) { deep--; continue; }
    if (deep === 0 && c === ',') { first = true; continue; }
    if (deep === 0 && first && /\w/.test(c)) { const m = /^(?:async\s+)?(\w+)\s*[(:]/.exec(s.slice(i)); if (m) got.push(m[1]); i += (m ? m[0].length - 1 : /^\w+/.exec(s.slice(i))[0].length) - 1; first = false; }
  }
  return got;
};
const code = fs.readdirSync(W).filter(f => f.endsWith('.js') && !['words.js', 'rules.js'].includes(f)).map(src).join('\n'), quoted = new Set([...code.matchAll(/'(\w+)'/g)].map(m => m[1]));
const now = {
  words: [...new Set([...src('words.js').matchAll(/(?:^|[{,\s])(\w+):\s*\[\s*['"]/gm)].map(m => m[1]))].filter(k => quoted.has(k)),  // every label and sentence that is really used somewhere
  orders: names(part('const DO = {', '\n};')), jobs: names(part('const JOBS = {', '\n};')), pages: names(part('const PAGE = {', '\n};')),
  ai: [...JarvisAsk.TOOLS.map(y => y.function.name), ...JarvisAsk.WEB, 'ask_person'], services: Object.keys(JarvisAsk.SERVICES), icons: [...part('const ICON = {', '\n};').matchAll(/(\w+): 'M/g)].map(m => m[1]),
  phone: [...new Set([...code.matchAll(/P\.call\('(\w+)'/g)].map(m => m[1]))],
};
const kept = fs.existsSync(FILE) ? JSON.parse(fs.readFileSync(FILE, 'utf8')) : { gone: {} };
if (process.argv[2] === 'add') { for (const k in now) kept[k] = [...new Set([...(kept[k] || []), ...now[k]])].filter(y => !(k + ':' + y in kept.gone)).sort(); fs.writeFileSync(FILE, '{\n' + Object.entries(kept).map(([k, v]) => ` "${k}": ${JSON.stringify(v)}`).join(',\n') + '\n}' + '\n'); }
let right = 0, n = 0; const is = (ok, what) => { n++; if (ok) right++; else { console.log('LOST', what); process.exitCode = 1; } };
for (const k in now) for (const y of kept[k] || []) is(now[k].includes(y), `${k}: ${y}`);
for (const [y, why] of Object.entries(kept.gone)) is(/^Ayan, \d+ \w+ \d{4}: /.test(why), `gone without the owner's word: ${y}`);

/* What stands on the Talk page at any moment, whatever JARVIS is doing. */
(async () => {
  const later = () => new Promise(f => setTimeout(f, 5)), on = {}, told = []; let k = 0, end = null, bar = null, page = null, card = null;
  const S = { lang: 'en', name: '', log: [], voice: false }, talk = {}, info = { ai: { google: true } }, scroller = { scrollHeight: 0, scrollTop: 0, clientHeight: 0, scrollTo() {} };
  const show = () => { bar = chat.composer(() => {}, () => { told.push('listen'); }); page = h('div', {}, chat.head(), chat.thread(), bar); page.root = true; };
  const chat = JarvisChat({ S, talk, h, button: (y, f) => h('button', { onclick: f }, y), icon: y => h('i', { class: y }), P: { on: (e, f) => { on[e] = f; }, call: async (name, a) => { told.push(name + (a && a.url ? ' ' + a.url : '')); if (name === 'aiAsk') { on.id = a.ask; return new Promise(f => { end = f; }); } } }, W: { lang: () => ['en', '', 'en-IN'] }, t: y => y, sheet: (...l) => { card = h('div', {}, l); card.root = true; return () => {}; }, web: { end() {}, handed: async () => null, screen: () => h('div'), where: () => null }, id: () => 'id' + ++k, info: () => info, page: () => scroller, show, here: () => true, clear() {}, calm: () => true, buzz() {}, mood() {}, toast() {}, keep() {}, note() {}, tell() {}, date: () => '', clock: () => '', day: () => '', job() {} });
  const has = (...l) => { const seen = []; const walk = e => { for (const y of e.kids) if (typeof y !== 'string' && !y.hidden) { if (y.tag === 'button') seen.push(y.a['aria-label'] || text(y)); walk(y); } }; walk(page); return l.filter(y => !seen.includes(y)); };
  const state = (what, ...l) => { chat.buttons(); const gone = has('chats', 'newChat', 'attach', ...l); is(!gone.length, `${what}: ${gone.join(', ')}`); };
  const write = s => { const f = bar.all('textarea')[0]; f.scrollHeight = 40; f.value = s; f.a.oninput ? f.a.oninput() : f.oninput(); };
  show(); state('at the start', 'tapToTalk'); write('hello'); state('while writing', 'tapToTalk', 'send'); write('');
  talk.ear = true; state('while listening', 'tapToStop'); talk.ear = false;
  chat.ask('explain rivers'); await later(); state('while JARVIS thinks', 'tapToTalk', 'tapToStop', 'edit'); write('and lakes'); state('writing while JARVIS works', 'tapToTalk', 'send'); write('');
  on.ai({ ask: on.id, line: 'data: ' + JSON.stringify({ choices: [{ delta: { tool_calls: [{ index: 0, id: 'c', function: { name: 'ask_person', arguments: '{"questions":[{"question":"Which?","options":["a","b"]}]}' } }] } }] }) }); end({ status: 200, text: '' }); await later(); state('while JARVIS asks', 'tapToTalk', 'tapToStop', 'qSkip', 'qGo'); chat.reply('a'); await later();
  on.ai({ ask: on.id, line: 'data: ' + JSON.stringify({ choices: [{ delta: { content: 'Rain.' } }] }) }); state('while it writes', 'tapToTalk', 'tapToStop'); end({ status: 200, text: '' }); await later();
  state('after the answer', 'tapToTalk', 'copy', 'readOut', 'share', 'goodAnswer', 'badAnswer', 'again', 'edit');
  // and they do what they say
  const press = async (y, e = page) => { const b = e.all('button').filter(z => !z.hidden && (z.a['aria-label'] || text(z)) === y).pop(); if (b) (b.onclick || b.a.onclick)({ currentTarget: h('b') }); await later(); return told.splice(0); };
  told.length = 0; is((await press('tapToTalk')).includes('listen'), 'the microphone listens');
  chat.ask('explain lakes'); await later(); told.length = 0; is((await press('tapToTalk')).includes('listen'), 'the microphone listens while JARVIS works'); is((await press('tapToStop')).includes('aiStop') && !chat.writing(), 'stop stops');
  const m = { who: 'ai', text: 'Wet.', from: [{ t: 'Lakes', u: 'https://lakes.example/' }], steps: [{ k: 'page', text: 'Lakes', u: 'https://lakes.example/', state: 'ok' }], took: 5000 }; chat.chat().msgs.push({ who: 'me', text: 'x' }, m); show();
  told.length = 0; const src1 = page.all('.from')[0].all('button')[0]; src1.a.onclick(); is(told.splice(0).join() === 'web https://lakes.example/', 'a source opens'); page.all('.way').pop().a.onclick(); is(!!card && /Lakes/.test(text(card)), 'the line opens the steps'); told.length = 0; card.all('.plain').pop().a.onclick(); is(told.join() === 'web https://lakes.example/', 'a step opens its page');
  for (const [y, what] of [['copy', 'copy'], ['readOut', 'speak'], ['share', 'share']]) is((await press(y)).includes(what), y);
  console.log(`${right} of ${n} still there`);
})();
