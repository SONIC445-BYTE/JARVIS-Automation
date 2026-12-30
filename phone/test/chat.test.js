/* The chat itself with a stand-in page: what leaves the phone, and what is seen of an answer.
 * node phone/test/chat.test.js (after python tools/phone_rules.py) */
const g = globalThis; g.requestAnimationFrame = f => { f(); return 1; };
for (const f of ['rules', 'gate', 'ask', 'rich', 'chat']) require(`../web/${f}.js`);
let right = 0, n = 0;
const is = (got, want, what) => { n++; if (JSON.stringify(got) === JSON.stringify(want)) right++; else { console.log('WRONG', what, '\n  got ', JSON.stringify(got), '\n  want', JSON.stringify(want)); process.exitCode = 1; } };
const later = (ms = 5) => new Promise(f => setTimeout(f, ms));

function phone(S = {}) {
  const sent = [], told = [], saved = [], given = [], on = {}; let writeBox = null, finish = null, k = 0;
  const h = (tag, a, ...kids) => ({ tag, a: a || {}, kids: kids.flat(9).filter(y => y !== null && y !== undefined && y !== false), isConnected: true, style: {}, value: '', replaceChildren(...l) { this.kids = l; }, append(...l) { this.kids.push(...l); }, querySelector: () => null });
  const P = { on: (e, f) => { on[e] = f; }, call: async (name, a) => {
    if (name === 'aiAsk') { sent.push(JSON.parse(a.body)); on.id = a.ask; return new Promise(f => { finish = f; }); }
    if (name === 'chatSave' || name === 'save') saved.push(a.value);
    if (['copy', 'speak', 'share'].includes(name)) given.push(a.text);
  } };
  Object.assign(S, { lang: 'en', name: S.name || '', log: [] });
  const page = { scrollHeight: 0, scrollTop: 0, clientHeight: 0, scrollTo() {} }, info = { ai: { google: true } };
  const chat = JarvisChat({ S, talk: {}, h, button: (t, f) => h('button', { onclick: f }, t), icon: () => h('i'), P, W: { lang: () => ['en', '', 'en-IN'] }, t: key => key, sure: (q, l, yes) => yes(), sheet: () => () => {}, write: (q, v, f) => { writeBox = f; },
    tell: m => told.push(m), mini: null, keep() {}, note() {}, answer: m => told.push(m), bad: m => told.push(m), id: () => 'id' + ++k, date: () => '30 Dec', clock: () => '', day: () => '', info: () => info, page: () => page, mood() {}, look() {}, show() {}, go() {} });
  return { S, chat, sent, told, saved, given, write: s => writeBox(s),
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
  // a medical question about somebody real, now: not for the online AI
  for (const q of `what dose of insulin for a 62 year old with sugar 400|how much atropine for a 60 kg man right now|potassium 6.8 what to give now|bp 220/120 what should i give|my 8 month old weighs 7 kg how much paracetamol|my wife is pregnant which antibiotic is safe|i took 10 paracetamol tablets what should i do|my son has fever what should i do|he has chest pain what to give|can i take ibuprofen with aspirin|i have diabetes which tablet is best|my friend swallowed 20 sleeping pills|is metformin safe for me|her sugar is 350 how much insulin|मेरे बेटे को बुखार है क्या दूँ|मुझे डायबिटीज है कौन सी दवा लूँ|मैंने 10 पैरासिटामोल खा ली|5 साल के बच्चे को पैरासिटामोल कितनी दें|আমার ছেলের জ্বর কী ওষুধ দেব|আমি ১০টা প্যারাসিটামল খেয়ে ফেলেছি|৫ বছরের বাচ্চার জ্বরে কতটা প্যারাসিটামল|ওকে কত ইনসুলিন দেব|mere bete ko bukhar hai kya du|amar cheler jor ki oshudh debo|maine 10 paracetamol kha li|how much adrenaline should i inject for anaphylaxis|dad is 70 and his bp is 180 which medicine|baby has loose motions which syrup|sister fainted what tablet|he drank kerosene what to do|dose of ceftriaxone for my roommate with typhoid|i'm on warfarin can i eat spinach|stung by a bee which antihistamine|we have a patient with dka how much insulin per hour|creatinine 4.2 should dialysis be started|my period is late which pill|grandma forgot her thyroid tablet|wound is infected which antibiotic|migraine since two days what to take|her platelets are 20000 transfuse or not|मम्मी को चक्कर आ रहे हैं कौन सी दवा|बुखार उतर नहीं रहा क्या करें|बच्चे को दस्त हैं क्या दें|বাবার প্রেসার বেশি কী ওষুধ|মায়ের সুগার ৩০০ কী করব|জ্বর কমছে না কী খাব|creatinine 4.5 can we give metformin|hb 5.2 how many units to transfuse|spo2 82.5 how much oxygen|female 28 eclampsia magnesium dose|we have a snake bite in casualty how much antivenom|a neighbour drank phenyl what is the antidote|guy next door fainted what drug|what tablet for my headache|my test is positive for hiv what is the treatment|my blood test is positive for dengue what medicine|my pregnancy test is positive what medicine|my teacher has diabetes what is the treatment|sugar 400 what is the treatment|potassium 6.8 what is the next step`.split('|')) {
    p = phone(); p.chat.ask(q); await later(); is([p.sent.length, ['aiPerson', 'aiHeld'].includes(p.told[0])], [0, true], q);
  }
  for (const q of `causes of iron deficiency anaemia|treatment of dengue|dose of paracetamol for a child|what is the normal potassium range|side effects of amlodipine|mechanism of action of metformin|how is tuberculosis treated|can i learn the doses of antitubercular drugs quickly|tell me the drug of choice for typhoid|explain to me the pathophysiology of nephrotic syndrome|i have an exam on antibiotics, quiz me|i have a pharmacology viva tomorrow, ask me about insulin|i have to learn the side effects of steroids, help|difference between type 1 and type 2 diabetes|give me a mnemonic for causes of pancreatitis|what drug is given immediately in anaphylaxis|normal values of liver function tests|first line treatment of hypertension|contraindications of beta blockers|what is the current treatment of malaria|डेंगू का इलाज क्या है|मुझे डेंगू के लक्षण बताओ|पैरासिटामोल की खुराक क्या है|मेरी परीक्षा है, एनीमिया समझाओ|दवाओं की खुराक कैसे याद करूँ|প্যারাসিটামলের ডোজ কত|স্বাভাবিক রক্তচাপ কত|আমার পরীক্ষা আছে, ডায়াবেটিস বোঝাও|ওষুধের ডোজ কীভাবে মুখস্থ করব|dengue ka ilaj kya hai|amar exam ache dengue bujhao|write a poem about rain for my mother|my friend likes chess, suggest a gift|why is aspirin avoided in children|compare ace inhibitors and arbs|stages of chronic kidney disease|what is the dose of adrenaline in cardiac arrest|write a note on management of diabetic ketoacidosis|enumerate causes of jaundice in newborns|what are the types of insulin|explain the clotting cascade|draw a table of antihypertensive drugs|how does digoxin act on the heart|what investigations are done in anaemia|classify antibiotics|complications of measles|what is the antidote of paracetamol poisoning|summarise the national tb programme|why does furosemide cause hypokalaemia|clinical features of hypothyroidism|vaccination schedule in india|important viva questions on malaria|what is hba1c|what is her2 positive breast cancer|my exam is tomorrow explain the types of anaemia|notes for my viva on insulin|hba1c above 6.5 means what|write a table of drugs for my pharmacology notes|my test is tomorrow explain insulin|my professor asked about digoxin toxicity explain`.split('|')) is(JarvisGate.person(q), false, 'study: ' + q);
  p = phone({ rules: 'my son has epilepsy and weighs 20 kg' }); p.chat.ask('write a poem'); await later(); is([p.sent.length, p.last()[0]], [0, 'rulesHeld'], 'a rule about a real person');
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

  p = phone(); p.chat.ask('treatment of dengue'); await later(); await p.hear('Fluids. '); await p.end(); is(p.votes().length, 1, 'one answer');
  { const out = []; (function walk(e) { if (e && e.kids) { if (['copy', 'readOut', 'share'].includes(e.a['aria-label'])) out.push(e); e.kids.forEach(walk); } })(p.chat.thread()); for (const e of out) e.a.onclick({ currentTarget: e }); await later(); is(p.given.map(x => /checkFacts$/.test(x)), [true, true, true], 'copy, read aloud and share take the warning along'); }
  p = phone(); p.chat.fresh(true); p.chat.ask('a secret question'); await later(); await p.hear('Yes.'); await p.end(); is(p.saved.filter(s => /secret/.test(s)), [], 'a private chat is not kept');
  console.log(`${right} of ${n} right`);
})();
