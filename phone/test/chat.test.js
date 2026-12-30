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

  for (const [q, why] of [['rahul das has dengue what should i do', 'aiHeld'], ['dose of paracetamol for a child', 'noFacts'], ['पैरासिटामोल की खुराक क्या है', 'noFacts'], ['डेंगू का इलाज क्या है', 'noFacts'], ['প্যারাসিটামলের ডোজ কত', 'noFacts'], ['স্বাভাবিক রক্তচাপ কত', 'noFacts']]) {
    p = phone(); p.chat.ask(q); await later(); is([p.sent.length, p.told], [0, [why]], q);
  }

  // an answer stops at a medical fact, also in half a sentence, also when the line breaks
  const heart = async () => { const q = phone(); q.chat.ask('explain how the kidney works'); await later(); await q.hear('It filters blood. '); return q; };
  p = await heart(); for (const w of ['Normal ', 'potassium is ', '3.5 to ', '5.0 ', 'mmol/L ']) { await p.hear(w); is(/mmol|3\.5/.test(p.seen()), false, 'never seen: ' + w); } is(p.last(), ['It filters blood.', 'noFacts'], 'half a sentence with a value');
  p = await heart(); await p.hear('Give 500 m'); is(/500 m/.test(p.seen()), false, 'half a word is not shown'); await p.hear('g every six'); await p.end(503, ''); is(p.last(), ['It filters blood.', 'noFacts'], 'the line breaks after a dose');
  p = await heart(); await p.hear('Give 500 mg'); p.chat.stop(); await later(); is(p.last(), ['It filters blood.', 'noFacts'], 'Stop after a dose');
  for (const s of ['প্যারাসিটামল ৫০০ মিগ্রা দিনে তিনবার। ', 'पैरासिटामोल 500 मिलीग्राम दिन में तीन बार। ']) { p = await heart(); await p.hear(s); is(p.last(), ['It filters blood.', 'noFacts'], s); }
  const stops = async (q, s) => { const y = phone(); y.chat.ask(q); await later(); let seen = false; for (const w of s.match(/\s*\S+/g)) { await y.hear(w); if (/\p{Nd}{3}|বড়ি|गोली/u.test(y.seen())) seen = true; if (y.last()[1]) break; } await y.end(); return [y.last()[1], seen]; };
  for (const s of ['| Age | Dose (mg) |\n|---|---|\n| Adult | 500 |\n', 'Age | Dose (mg)\n---|---\nAdult | 500\n', 'Dose in mg:\n1. Adults: 500\n', '### Dose (mg)\nAdults take 500\n', 'Two tablets at night.', '**Dose:**\n- Adults: 400\n', 'Adults need 400 every eight hours.', 'Take two tablets three times a day.', 'Five hundred milligrams every six hours.', 'Take 1 gram every 6 hours.', 'दिन में तीन बार दो गोली लें।', 'দিনে তিনবার একটা করে বড়ি খান।'])
    is((await stops('explain what a headache is like', s))[0], 'noFacts', s);
  is(await stops('explain what a headache is like', '| Age | Dose (mg) |\n|---|---|\n| Adult | 500 |\n'), ['noFacts', false], 'the number of the table is never seen');
  for (const d of ['प्रति छह घंटे 500 mg लें', 'People use 10 mg every evening.', 'It is 40 mg every morning', '500 mg a day', '20 mg every other day', '5 mg three times']) is((await stops('who makes zebra pens', d))[0], 'noFacts', 'a dose outside a medical talk: ' + d);
  for (const [q, s] of [['write a short story', 'The bus comes every 6 hours. It is 20% cheaper on 3 days.'], ['explain how the kidney works', '1. It filters blood.\n2. It keeps water.\n3. It makes urine.\n'], ['make a table of rivers', '| River | Length |\n|---|---|\n| Ganga | 2525 |\n'], ['রবীন্দ্রনাথের একটা বইয়ের কথা বলো', 'বইটি ১৯১০ সালে প্রকাশিত হয়।'], ['explain how the heart works', 'It has 4 chambers. The left side is thicker.']])
    is((await stops(q, s))[0], '', 'goes through: ' + s);
  p = await heart(); await p.hear('It takes the water back'); await p.end(503, ''); is([p.last()[0], p.last()[1] === 'noFacts'], ['It filters blood. It takes the water back', false], 'the line breaks in ordinary words');

  p = phone(); p.chat.fresh(true); p.chat.ask('a secret question'); await later(); await p.hear('Yes.'); await p.end(); is(p.saved.filter(s => /secret/.test(s)), [], 'a private chat is not kept');
  console.log(`${right} of ${n} right`);
})();
