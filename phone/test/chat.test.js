/* The chat itself with a stand-in page: what leaves the phone, and what is seen of an answer.
 * node phone/test/chat.test.js (after python tools/phone_rules.py) */
const g = globalThis; g.requestAnimationFrame = f => { f(); return 1; };
for (const f of ['rules', 'gate', 'ask', 'rich', 'chat']) require(`../web/${f}.js`);
let right = 0, n = 0;
const is = (got, want, what) => { n++; if (JSON.stringify(got) === JSON.stringify(want)) right++; else { console.log('WRONG', what, '\n  got ', JSON.stringify(got), '\n  want', JSON.stringify(want)); process.exitCode = 1; } };
const later = (ms = 5) => new Promise(f => setTimeout(f, ms));

function phone(S = {}) {
  const sent = [], told = [], saved = [], on = {}; let writeBox = null, finish = null, k = 0;
  const h = (tag, a, ...kids) => ({ tag, a: a || {}, kids: kids.flat(9).filter(y => y !== null && y !== undefined && y !== false), isConnected: true, style: {}, value: '', replaceChildren(...l) { this.kids = l; }, append(...l) { this.kids.push(...l); }, querySelector: () => null });
  const P = { on: (e, f) => { on[e] = f; }, call: async (name, a) => {
    if (name === 'aiAsk') { sent.push(JSON.parse(a.body)); on.id = a.ask; return new Promise(f => { finish = f; }); }
    if (name === 'chatSave' || name === 'save') saved.push(a.value);
  } };
  Object.assign(S, { lang: 'en', name: S.name || '', log: [] });
  const page = { scrollHeight: 0, scrollTop: 0, clientHeight: 0, scrollTo() {} }, info = { ai: { google: true } };
  const chat = JarvisChat({ S, talk: {}, h, button: (t, f) => h('button', { onclick: f }, t), icon: () => h('i'), P, W: { lang: () => ['en', '', 'en-IN'] }, t: key => key, sure: (q, l, yes) => yes(), sheet: () => () => {}, write: (q, v, f) => { writeBox = f; },
    tell: m => told.push(m), mini: null, keep() {}, note() {}, answer: m => told.push(m), bad: m => told.push(m), id: () => 'id' + ++k, date: () => '30 Dec', clock: () => '', day: () => '', info: () => info, page: () => page, mood() {}, look() {}, show() {}, go() {} });
  return { S, chat, sent, told, saved, write: s => writeBox(s),
    async hear(text) { on.ai({ ask: on.id, line: 'data: ' + JSON.stringify({ choices: [{ delta: { content: text } }] }) }); await later(); },
    async end(status = 200, text = '') { finish({ status, text }); await later(); },
    last: () => { const m = chat.chat().msgs.slice(-1)[0]; return m ? [m.text, m.end || ''] : []; },
    seen: () => JSON.stringify(chat.thread().kids.slice(-1)[0].kids[0].kids, (key, v) => typeof v === 'function' ? undefined : v),
    votes: () => { const all = []; (function walk(e) { if (e && e.kids) { if (e.a['aria-label'] === 'badAnswer') all.push(e); e.kids.forEach(walk); } })(chat.thread()); return all; } };
}

(async () => {
  let p = phone(); p.chat.ask('write a poem about the sea'); await later();
  is([p.sent.length, p.sent[0].messages[1].content], [1, 'write a poem about the sea'], 'an ordinary question goes out');
  await p.hear('Blue '); await p.hear('waves.'); await p.end(); is(p.last(), ['Blue waves.', ''], 'its answer');

  // the person's own rules go along with every question: they pass the same gate, however they came there
  p.votes()[0].a.onclick(); p.write('Always remember: my patient Sunita Devi in bed 4 has HIV');
  is([p.S.rules || '', p.told], ['', ['rulesHeld']], 'a remark about a patient does not become a rule');
  p.votes()[0].a.onclick(); p.votes()[0].a.onclick(); p.write('use simpler words'); is(p.S.rules, 'use simpler words', 'an ordinary remark does');
  for (const rules of ['Ramesh Kumar, 54, bed 12, tuberculosis: help me with him', 'short answers\nराहुल दास को डेंगू है', 'my patient Sunita Devi has HIV']) {
    p = phone({ rules }); p.chat.ask('write a poem about the sea'); await later(); is([p.sent.length, p.last()[0]], [0, 'rulesHeld'], 'old rules: ' + rules);
  }
  p = phone({ rules: 'I am a medical student. Short answers, simple words.', name: 'Ayan' }); p.chat.ask('write a poem about the sea'); await later();
  is([p.sent.length, /medical student/.test(p.sent[0].messages[0].content), /called Ayan/.test(p.sent[0].messages[0].content)], [1, true, true], 'ordinary rules go along');
  p = phone(); p.chat.chat().msgs.push({ who: 'me', text: 'rahul das has dengue' }, { who: 'ai', text: 'x' }); p.chat.ask('write a poem'); await later(); is([p.sent.length, p.last()[0]], [0, 'aiHeld'], 'an old message of the chat');

  for (const [q, why] of [['rahul das has dengue what should i do', 'aiHeld'], ['my patient in bed 4 needs a dose of insulin', 'aiHeld'], ['राहुल दास को डेंगू है', 'aiHeld']]) {
    p = phone(); p.chat.ask(q); await later(); is([p.sent.length, p.told], [0, [why]], q);
  }
  // study questions about medicine go out (owner, 30 Dec); the answer carries a warning from its first word
  for (const q of ['dose of paracetamol for a child', 'causes of iron deficiency anaemia', 'treatment of dengue', 'डेंगू का इलाज क्या है', 'প্যারাসিটামলের ডোজ কত', 'স্বাভাবিক রক্তচাপ কত']) {
    p = phone(); p.chat.ask(q); await later(); is([p.sent.length, p.told], [1, []], q); is(/for study only/.test(p.sent[0].messages[0].content) && /do not help to treat/.test(p.sent[0].messages[0].content), true, 'what the model is told');
    await p.hear('Here it is '); is(/checkFacts/.test(p.seen()), true, 'warned at once: ' + q); await p.end(); is([p.last(), /"check":true/.test(p.saved.join())], [['Here it is ', ''], true], 'and it is kept: ' + q);
  }

  // the warning also comes when only the answer states a fact, however it is written
  const marked = async (q, s, status = 200) => { const y = phone(); y.chat.ask(q); await later(); is(/checkFacts/.test(y.seen()), false, 'no warning before: ' + q); for (const w of s.match(/\s*\S+/g)) await y.hear(w); await y.end(status); return [y.last()[0] === s.trimEnd() || y.last()[0], /checkFacts/.test(y.seen())]; };
  const pain = 'explain what a headache is like', heart = 'explain how the kidney works';
  for (const [q, s] of [[heart, 'It filters blood. Normal potassium is 3.5 to 5.0 mmol/L .'], [heart, 'It filters blood. Give 500 mg every six'], [heart, 'It filters blood. প্যারাসিটামল ৫০০ মিগ্রা দিনে তিনবার।'], [heart, 'पैरासिटामोल 500 मिलीग्राम दिन में तीन बार।'],
    [pain, '| Age | Dose (mg) |\n|---|---|\n| Adult | 500 |'], [pain, 'Age | Dose (mg)\n---|---\nAdult | 500'], [pain, 'Dose in mg:\n1. Adults: 500'], [pain, '### Dose (mg)\nAdults take 500'], [pain, 'Two tablets at night.'], [pain, '**Dose:**\n- Adults: 400'],
    [pain, 'Adults need 400 every eight hours.'], [pain, 'Take two tablets three times a day.'], [pain, 'Five hundred milligrams every six hours.'], [pain, 'Take 1 gram every 6 hours.'], [pain, 'दिन में तीन बार दो गोली लें।'], [pain, 'দিনে তিনবার একটা করে বড়ি খান।'],
    ...['प्रति छह घंटे 500 mg लें', 'People use 10 mg every evening.', 'It is 40 mg every morning', '500 mg a day', '20 mg every other day', '5 mg three times'].map(d => ['who makes zebra pens', d])]) is(await marked(q, s), [true, true], 'marked: ' + s);
  is(await marked(heart, 'It filters blood. Give 500 mg every six', 503), [true, true], 'also when the line breaks');
  for (const [q, s] of [['write a short story', 'The bus comes every 6 hours. It is 20% cheaper on 3 days.'], [heart, '1. It filters blood.\n2. It keeps water.\n3. It makes urine.'], ['make a table of rivers', '| River | Length |\n|---|---|\n| Ganga | 2525 |'], ['রবীন্দ্রনাথের একটা বইয়ের কথা বলো', 'বইটি ১৯১০ সালে প্রকাশিত হয়।'], ['explain how the heart works', 'It has 4 chambers. The left side is thicker.']])
    is(await marked(q, s), [true, false], 'not marked: ' + s);
  p = phone(); p.chat.ask(heart); await later(); await p.hear('Give 500 m'); is(/500 m/.test(p.seen()), false, 'half a word is not shown');

  p = phone(); p.chat.fresh(true); p.chat.ask('a secret question'); await later(); await p.hear('Yes.'); await p.end(); is(p.saved.filter(s => /secret/.test(s)), [], 'a private chat is not kept');
  console.log(`${right} of ${n} right`);
})();
