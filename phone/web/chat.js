/* The chats with the online AI on the screen. app.js gives it its small tools and the jobs of the phone.
 * Several answers can be written at the same time, one in each chat. Pictures are only kept in memory. */
(function (root) {
'use strict';
const A = root.JarvisAsk, G = root.JarvisGate, { rich, spoken, growing } = root.JarvisRich;
root.JarvisChat = function (x) {
const { S, talk, h, button, icon, P, W, t, sure, keep, note, answer, id, date, clock, day } = x;
let c = empty(), list = [], pics = [], models = {}, field = null, box = null, draft = '', follow = true;
/* the answers that are being written, by chat: starting or opening another chat stops none of them */
const web = x.web;  // JARVIS's own browser (browse.js)
const working = () => P.call('working', { on: runs.size > 0 }).catch(() => {});
const runs = new Map(), nodes = new WeakMap(), lately = new Map();  // lately: the chats of today as they are, with pictures and open questions
function empty(secret) { return { id: id(), title: '', at: Date.now(), msgs: [], secret: !!secret }; }
const ai = () => (S.ai = Object.assign({ service: 'google', model: {}, effort: 'low', use: {} }, S.ai));
const ready = () => !!(G.ready && (x.info().ai || {})[ai().service]);
const service = () => A.SERVICES[ai().service], model = () => ai().model[ai().service] || service().model;
const link = url => P.call('web', { url }).catch(() => {});
const iconButton = (ic, label, on, kind) => h('button', { type: 'button', class: 'icon' + (kind ? ' ' + kind : ''), 'aria-label': label, title: label, onclick: on }, icon(ic));
const now = () => runs.get(c.id) || null;
const open = () => c.msgs.length > 0;
const seen = chat => chat === c && x.here();

// ------------------------------------------------------------ keeping
const listed = () => P.call('save', { key: 'chats', value: JSON.stringify(list) }).catch(() => {});
function keepChat(k) {
  k = k || c;
  if (k.secret || gone.has(k.id) || !k.msgs.some(m => !m.local)) return;  // gone: deleted, whatever still finishes in it
  k.at = Date.now();
  const e = list.find(y => y.id === k.id), about = { id: k.id, title: k.title, at: k.at };
  if (e) Object.assign(e, about); else list.unshift(about);
  listed();
  P.call('chatSave', { id: k.id, value: JSON.stringify({ ...k, msgs: k.msgs.map(({ pics: p, acts, turn, ...m }) => ({ ...m, ...(m.did && { did: m.did.map(({ name, text, ok }) => ({ name, text, ok })) }), ...(p && p.length && { had: p.length }), ...(m.steps && { steps: m.steps.map(({ k, text, state, u }) => ({ k, text, u, state: ['now', 'you'].includes(state) ? 'no' : state })) }) })) }) }).catch(() => {});
  lately.delete(k.id); lately.set(k.id, k); if (lately.size > 12) lately.delete(lately.keys().next().value);
}
/* a private chat is kept nowhere, so its answer ends when the person leaves it */
function leave() { const r = now(); if (r && c.secret) { r.dropped = true; end(r, true); } }
async function openChat(i) {
  if (i !== c.id) leave();
  const r = runs.get(i), there = r ? r.chat : lately.get(i);
  if (there) c = there; else try { const had = await P.call('chatLoad', { id: i }); if (!had) return; c = JSON.parse(had); for (const m of c.msgs) for (const d of m.did || []) if (d.ok === null) d.ok = false; } catch (e) { return; }  // what still waited for a tap then, waits no more
  const e = list.find(y => y.id === i); if (e && e.new) { e.new = false; listed(); }
  pics = []; draft = ''; follow = true; x.clear(); x.show(true); down(true);
}
function fresh(secret) { leave(); c = empty(secret); pics = []; draft = ''; follow = true; x.clear(); x.show(true); }
const gone = new Set();
function drop(i) { const r = runs.get(i); gone.add(i); if (r) { r.dropped = true; end(r, true); } list = list.filter(y => y.id !== i); listed(); lately.delete(i); P.call('chatDrop', { id: i }).catch(() => {}); if (c.id === i) c = empty(); }

// ------------------------------------------------------------ asking
/* ends an answer; `cut`: the person wanted it */
function end(r, cut) { if (r.over) return; r.cut = !!cut; P.call('aiStop', { ask: r.id }).catch(() => {}); r.end(); }
function stop() { const r = now(); if (!r) return; if (r.next) { draft = r.next.said; pics = r.next.pics; r.next = null; } end(r, true); }
const refuse = (said, why) => answerHere(said, t(why), { mood: 'warn', after: 'warn' });
/* what JARVIS itself says: in an open chat it is a part of the talk (it never goes to the AI), else it stands under the robot */
const answerHere = (said, text, o) => { x.clear(); talk.you = said; talk.turn = id(); answer(text, o); };
function say(you, text, o) {
  let m = c.msgs[c.msgs.length - 1];
  if (!m || !m.local || m.who !== 'ai' || m.turn !== talk.turn) {
    if (you) add({ who: 'me', text: you, at: Date.now(), local: true, turn: talk.turn });
    m = { who: 'ai', at: Date.now(), local: true, turn: talk.turn }; m.text = text; m.acts = o.acts; m.two = o.two; add(m);
  } else { Object.assign(m, { text, acts: o.acts, two: o.two }); redraw(m); }
  keepChat();
}
/* the person's own words go to the online AI, if the rules let them */
function ask(said) {
  const mine = pics;
  if (!ready()) return x.bad(t('aiNone'), { acts: [[t('setUp'), () => x.go('more', 'ai'), 'main'], [t('canDo'), () => x.go('more')]] });
  if (G.why(said)) return refuse(said, 'aiHeld');
  if (G.person(said)) return refuse(said, 'aiPerson');
  if (!mine.length) return send(said, []);
  if (!service().pictures) return refuse(said, 'noEyes');
  sure(t('picSure', service().name), t('picSend'), () => { pics = []; send(said, mine.map(p => p.data)); }, 'main', () => { draft = said; x.show(); });
}
function send(said, sent) {
  const r = now(), was = open();
  x.clear(); follow = true; if (box && box.last) settle(box.last);
  if (r) { r.next = { said: [r.next && r.next.said, said].filter(Boolean).join('\n'), pics: sent.map(data => ({ data })) }; drawNext(); down(); return; }  // it waits for the answer that is being written
  if (!c.title) c.title = A.title(said || t('photo'));
  if (was) add({ who: 'me', text: said, at: Date.now(), pics: sent }); else c.msgs.push({ who: 'me', text: said, at: Date.now(), pics: sent });
  run(c, {}, !was);
}
/* the last look at everything that goes along, whoever wrote it and whenever: '' or the text that says why not */
function held(msgs) {
  if (rulesHeld(S.rules)) return 'rulesHeld';
  for (const m of msgs) if (m.who === 'me' && !m.local) { if (G.why(m.text)) return 'aiHeld'; if (G.person(m.text)) return 'aiPerson'; }
  return '';
}
const lastAsked = msgs => msgs.filter(m => m.who === 'me' && !m.local).pop();
/* the last question was about a medical fact: the warning stands there from the first word */
const asked = msgs => { const q = lastAsked(msgs); return !!q && G.fact(q.text); };
const rulesHeld = r => !!r && (!!G.why(r) || r.split('\n').some(s => !!G.why(s) || G.person(s)));
/* the person's own rules go along with every question, so they pass the gate too; false when they don't */
function setRules(r) { if (rulesHeld(r)) { x.tell(t('rulesHeld')); return false; } S.rules = r; keep(); return true; }
/* one answer. how: {plain: without the wish how hard to think, bare: without the phone's own jobs} */
async function run(chat, how, anew) {
  const no = held(chat.msgs);
  if (no) { const m = { who: 'ai', text: t(no), local: true }; if (chat === c && !anew) add(m); else { chat.msgs.push(m); if (seen(chat)) x.show(true); } x.mood('warn'); return; }
  const m = { who: 'ai', text: '', at: Date.now(), check: asked(chat.msgs) }, a = ai(), states = G.walker(chat.msgs.some(y => y.who === 'me' && G.health(y.text)));
  let rest = '', fault = '', r = A.reader(), calls = [], waits = 0;
  const me = { id: id(), chat, m, shown: 0, next: null, over: false, cut: false, links: [], more: [], redraw: () => drawSteps(me) };
  runs.set(chat.id, me); keepChat(chat); working();
  me.hear = line => {
    if (me.over) return;
    const more = r.feed(line); if (!more) return;
    m.text += more; rest += more;
    const [done, left] = A.sentences(rest); rest = left;
    if (!m.check && done.some(states)) m.check = true;  // a dose, a treatment, a normal value: it stays, with a warning under it
    wake();
  };
  me.end = () => {
    if (me.over) return; me.over = true; runs.delete(chat.id); working(); web.end(me);
    if (states(rest)) m.check = true;
    if (r.use) count(r.use);
    if (me.cut) m.end = 'cutShort'; else if (fault) m.end = fault; else if (r.end === 'length') m.end = 'tooLong';
    for (const y of m.steps || []) if (['now', 'you'].includes(y.state)) y.state = 'no';
    if (!m.text && me.cut && !m.steps && chat.msgs.includes(m)) chat.msgs.splice(chat.msgs.indexOf(m), 1);
    if (me.dropped) return;
    if (!me.cut && !fault && calls.length) jobs(chat, m, calls.slice(0, 5));
    keepChat(chat); finish(me, fault);
  };
  if (seen(chat) && !anew) add(m); else { chat.msgs.push(m); if (seen(chat)) x.show(anew); }
  buttons(); x.mood('think');
  /* each round is one question to the service; what the browser found goes along with the next one */
  for (let round = 0; ; round++) {
    let got; r = A.reader(); me.id = id();
    try { got = await P.call('aiAsk', { ask: me.id, service: a.service, body: JSON.stringify(A.body(chat.msgs.slice(0, chat.msgs.indexOf(m)), { service: a.service, model: model(), effort: a.effort, ...how, more: me.more, last: round >= ROUNDS, lang: S.lang, name: chat.secret || G.why(S.name) ? '' : S.name, rules: S.rules || '', now: Date.now() })) }); }
    catch (e) { got = { status: e.message === 'no_key' ? 401 : 0, text: '' }; }
    if (me.over) return;
    const bad = r.bad || (got.status === 200 ? (m.text || r.calls.length ? '' : 'failed') : A.problem(got.status, got.text)), again = bad === 'effort' && !how.plain ? { plain: true } : bad === 'tools' && !how.bare ? { bare: true } : null;
    if (again) { const why = held(chat.msgs); if (why) { fault = why; m.bad = true; break; } how = { ...how, ...again }; round--; continue; }
    if (['limit', 'busy'].includes(bad) && round && waits < 2) {  // the free service allows few questions a minute: not the end of a job that has begun
      waits++; const step = put(me, { k: 'wait', text: t('webSlow'), state: 'now' }); await new Promise(f => setTimeout(f, x.pause || 20000)); if (me.over) return; m.steps.splice(m.steps.indexOf(step), 1); me.redraw(); round--; continue;
    }
    if (bad && !(bad === 'offline' && m.text)) { fault = { key: 'aiKey', limit: 'aiLimit', model: 'aiModel', big: 'aiBig', offline: 'aiOffline', busy: 'aiBusy', place: 'aiPlace' }[bad] || 'aiFailed'; m.bad = true; break; }
    if (bad) { me.cut = true; break; }
    calls.push(...r.calls.filter(k => !A.WEB.has(k.name)));
    const steps = r.calls.filter(k => A.WEB.has(k.name)).slice(0, 3);
    if (!steps.length || round >= ROUNDS) {
      const got = round < ROUNDS ? await web.handed(me, step => put(me, step)) : null; if (me.over) return; if (!got) break;
      if (r.use) count(r.use); me.more.push({ role: 'assistant', content: m.text.slice(-2000) || '(waiting)' }, { role: 'user', content: 'The person took the browser over and gives you this page:\n' + taken(me, got.step, got.y) }); if (m.text) { m.text += '\n\n'; rest += '\n\n'; } continue;
    }
    if (r.use) count(r.use);
    if (m.text) { m.text += '\n\n'; rest += '\n\n'; }
    me.more.push({ role: 'assistant', content: steps.map(k => `(${k.name}: ${String(k.args.query || k.args.link || '').slice(0, 200)})`).join('\n') });
    const texts = []; for (const k of steps) { texts.push(await (k.name === 'search_web' ? search : read)(me, k.args)); if (me.over) return; }
    me.more.push({ role: 'user', content: texts.join('\n\n') });
  }
  if (!m.text && !calls.length && !fault && !me.cut) { fault = 'aiFailed'; m.bad = true; }
  me.end();
}
const ROUNDS = 8, B = root.JarvisBrowse;
/* a step of the browser, as a line in the answer */
function put(me, step) { (me.m.steps = me.m.steps || []).push(step); me.redraw(); return step; }
const NOT = { over: '', notRead: 'NOT READ: the person did not want this page to be read. Go on without it.', failed: 'NOT DONE: the page did not open. Try another one.', patient: 'NOT READ: the app held this page back. Go on without it.' };
async function search(me, args) {
  const q = String(args.query || '').replace(/\s+/g, ' ').trim().slice(0, 200), step = put(me, { k: 'search', text: q, state: 'now' }), end = (state, said) => { step.state = state; if (!me.over) me.redraw(); return said; };
  if (!q || G.why(q) || G.person(q)) return end('no', 'NOT DONE: the app does not search for that.');
  const y = await web.go(me, step, B.searchPage(q)); if (typeof y === 'string') return end('no', NOT[y]);
  const list = B.hits(y); step.n = list.length; return end(list.length ? 'ok' : 'no', B.found(q, list, me.links));
}
async function read(me, args) {
  const m = me.m, chat = me.chat, url = B.mayOpen(args.link, me.links, chat.msgs.filter(y => y.who === 'me' && !y.local).map(y => y.text).concat(chat.msgs.flatMap(y => (y.from || []).map(f => f.u))));
  const step = put(me, { k: 'page', text: url ? (me.links.find(y => y.u === url) || { t: B.host(url) }).t : String(args.link).slice(0, 80), u: url, state: 'now' }), end = (state, said) => { step.state = state; if (!me.over) me.redraw(); return said; };
  if (!url) return end('no', 'NOT DONE: you may open links by their number, addresses the person wrote, and front pages.');
  me.pages = me.pages || new Map();
  let y = me.pages.get(url); if (!y) { y = await web.go(me, step, url); if (typeof y !== 'string') me.pages.set(url, y); }
  return taken(me, step, y, args.part);
}
/* a page that was read: a source, a finished step and the text for the AI */
function taken(me, step, y, part) {
  const m = me.m, end = (state, said) => { step.state = state; if (!me.over) me.redraw(); return said; };
  if (typeof y === 'string') return end('no', NOT[y]);
  if (y.mine && G.why(y.title + '\n' + y.text)) return end('no', NOT.patient);  // what stands behind the person's own sign-in can be about a patient
  m.from = m.from || []; let n = m.from.findIndex(f => f.u === y.url) + 1; if (!n) { m.from.push({ t: (y.title || B.host(y.url)).slice(0, 120), u: y.url }); n = m.from.length; }
  step.text = (y.title || step.text).slice(0, 120); step.u = y.url; return end('ok', B.page(y, n, part, me.links));
}
/* after an answer: the rest of it on the page, the next question of this chat, or a word when the person is somewhere else */
function finish(r, fault) {
  const { m, chat, next } = r, here = seen(chat);
  if (here) { if (r.cut || fault || next || !still(r)) settle(r); else { box.last = r; wake(); } }
  else { if (box) box.stale = true; const e = list.find(y => y.id === chat.id), dot = document.querySelector('.chatsbutton i'); if (e && !r.cut) { e.new = true; listed(); if (dot) dot.hidden = false; } if (!r.cut) x.toast(t('chatReady', chat.title || t('chats')), t('open'), () => openChat(chat.id), chat); }
  buttons();
  if (here && !next) {
    x.mood(fault ? 'warn' : m.end ? 'hello' : 'done');
    const aloud = withNote(m, spoken(m.text).slice(0, 1500));
    if (S.voice && talk.aloud && m.text && !r.cut) P.call('speak', { text: aloud, lang: W.lang()[2] }).then(() => x.mood('hello'), () => {}); else setTimeout(() => { if (!now()) x.mood('hello'); }, 1800);
  }
  if (next && !r.cut) { const q = { who: 'me', text: next.said, at: Date.now(), pics: next.pics.map(p => p.data) }; if (here) add(q); else chat.msgs.push(q); drawNext(); run(chat, {}); }
}
function count(u) { const d = new Date().toDateString(), k = ai().service, a = ai().use; if (a.day !== d) S.ai.use = { day: d }; const y = S.ai.use[k] = S.ai.use[k] || [0, 0]; y[0]++; y[1] += u.in + u.out; keep(); }
function again() { if (now()) return; const last = c.msgs[c.msgs.length - 1]; if (!last || last.local) return; if (last.who === 'ai') { c.msgs.pop(); const e = nodes.get(last); if (e) e.remove(); } if (c.msgs.length) run(c, {}); }
P.on('ai', y => { for (const r of runs.values()) if (r.id === y.ask) return r.hear(y.line); });

// ------------------------------------------------------------ what the AI wants the phone to do
/* The model only names a job; app.js does it, or asks first (calls, messages, the PC, and everything when a picture
 * or a PDF is in this chat, because its text is somebody else's). m.did: [{name, text, ok}] stays with the chat. */
function jobs(chat, m, calls) {
  const careful = chat.msgs.some(y => (y.pics || []).length > 0 || !!y.had || !!y.steps);  // earlier pictures and answers from websites go along with every later question
  m.did = calls.map(k => ({ name: k.name, text: '', ok: null }));
  calls.forEach((k, n) => {
    const d = m.did[n], put = o => { Object.assign(d, { acts: null }, o); keepChat(chat); if (seen(chat)) redraw(m); };
    x.job(k.name, k.args, careful, put, !!chat.secret);
  });
}

// ------------------------------------------------------------ the screen
const near = () => { const p = x.page(); return p.scrollHeight - p.scrollTop - p.clientHeight < 90; };
const down = hard => requestAnimationFrame(() => { const p = x.page(); p.scrollTo({ top: p.scrollHeight, behavior: hard || runs.size ? 'auto' : 'smooth' }); });
const ended = s => s.replace(/\S+$/, '');  // without the word that is still being written
const withFrom = (m, s) => m.from && m.from.length ? s + '\n\n' + t('sources') + '\n' + m.from.map((f, n) => `[${n + 1}] ${f.t}\n${f.u}`).join('\n') : s;
const withNote = (m, s) => m.check ? s + '\n\n' + t('checkFacts') : s;  // the warning goes where the answer goes
const still = r => { const p = r.pen; return p && p.box.isConnected && !x.calm() && r.shown < r.m.text.length; };

/* The words appear at an even pace, however unevenly they arrive: each frame shows a part of what is waiting. */
let ticking = 0;
const wake = () => { if (!ticking) ticking = requestAnimationFrame(tick); };
function tick() {
  ticking = 0;
  const r = now() || (box && box.last) || null;
  if (!r || !seen(r.chat) || !r.pen || !r.pen.box.isConnected) return;
  const text = r.over ? r.m.text : ended(r.m.text);
  if (r.shown < text.length) {
    let to = x.calm() ? text.length : r.shown + Math.max(2, Math.ceil((text.length - r.shown) / 14));
    while (to < text.length && !/\s/.test(text[to])) to++;
    r.shown = to; r.pen.write(text.slice(0, to));
    if (r.pen.wait) { r.pen.wait.remove(); r.pen.wait = null; }
    if (follow) { const p = x.page(); p.scrollTop = p.scrollHeight; }
  }
  if (r.m.check && r.shown && !r.pen.note) { r.pen.note = h('p', { class: 'warnline' }, t('checkFacts')); r.pen.box.after(r.pen.note); }
  if (r.shown < text.length) wake(); else if (box.last === r) settle(r);
}
/* the steps of the browser: a line each, with what the person has to do */
const stepsOf = m => (m.steps || []).map(y => h('div', { class: 'step ' + y.state }, icon({ search: 'search', page: 'page', wait: 'clock' }[y.k] || 'page'), h('div', {}, y.u && y.state === 'ok' ? h('button', { type: 'button', class: 'plain', onclick: () => link(y.u) }, y.text) : h('span', {}, y.text), y.why ? h('p', {}, y.why) : null, y.acts && y.tap ? h('div', { class: 'acts two' }, y.acts.map(([label, what], n) => button(label, () => y.tap && y.tap(what), n ? '' : 'main'))) : null)));
function drawSteps(r) { if (r.pen && r.pen.steps && r.pen.box.isConnected) { r.pen.steps.replaceChildren(...stepsOf(r.m)); if (follow) down(); } else if (box) box.stale = true; }
/* the finished answer with its buttons, in the place of the growing one */
function settle(r) { if (box) box.last = null; redraw(r.m); if (follow) down(); }

function show(m) {
  const out = m.steps && m.steps.length ? [h('details', { class: 'steps' }, h('summary', {}, t(m.from && m.from.length === 1 ? 'webDone1' : 'webDone', String((m.from || []).length))), stepsOf(m))] : [];
  out.push(...rich(m.text, h, link));
  if (m.from && m.from.length) out.push(h('div', { class: 'from' }, h('small', { class: 'soft' }, t('sources')), m.from.map((f, n) => h('button', { type: 'button', onclick: () => link(f.u) }, h('b', {}, String(n + 1)), h('span', {}, f.t, h('small', {}, B.host(f.u)))))));
  if (m.check && m.text.trim()) out.push(h('p', { class: 'warnline' }, t('checkFacts')));
  if (m.end) out.push(h('p', { class: m.end === 'cutShort' || m.end === 'tooLong' ? 'soft small' : 'warnline' }, t(m.end)));
  for (const d of m.did || []) out.push(h('div', { class: 'did' + (d.ok === false ? ' not' : '') }, icon(d.ok === null ? 'clock' : d.ok ? 'tick' : 'x'), h('div', {}, h('p', {}, d.text || t('failed')), d.acts && d.acts.length ? h('div', { class: 'acts' + (d.two ? ' two' : '') }, d.acts.map(a => button(a[0], a[1], a[2] || '', a[3]))) : null)));
  if (m.acts && m.acts.length) out.push(h('div', { class: 'acts' + (m.two ? ' two' : '') }, m.acts.map(a => button(a[0], a[1], a[2] || '', a[3]))));
  return out;
}
const vote = (m, v) => () => { m.vote = m.vote === v ? 0 : v; keepChat(); redraw(m); if (m.vote === -1) x.write(t('whatBetter'), '', s => { setRules(((S.rules || '').trim() + '\n' + s).trim()); }); };
/* the question is taken back, so its answer ends and does nothing any more */
const change = m => () => { const k = c.msgs.indexOf(m), r = now(); draft = [m.text, r && r.next && r.next.said].filter(Boolean).join('\n'); if (r) { r.dropped = true; end(r, true); } c.msgs = c.msgs.slice(0, k); if (!k) c.title = ''; x.show(); if (field) field.focus(); };
function bubble(m) {
  const k = c.msgs.indexOf(m), lastMine = lastAsked(c.msgs) === m, last = k === c.msgs.length - 1, r = now(), live = !!r && r.m === m;
  let e;
  if (m.who === 'me') e = h('div', { class: 'mine' }, h('div', { class: 'said' }, (m.pics || []).length ? h('div', { class: 'pics' }, m.pics.map(p => h('img', { src: p, alt: '' }))) : m.had ? h('small', {}, t('picGone', String(m.had))) : null, m.text ? h('p', { class: 'words' }, m.text) : null),
    lastMine && k >= c.msgs.length - 2 ? iconButton('pen', t('edit'), change(m), 'small edit') : null);
  else if (live) {
    const b = h('div', { class: 'rich words' }), wait = h('p', { class: 'soft wait' }, t('thinking'), h('i', {}), h('i', {}), h('i', {}));
    r.pen = { box: b, wait: r.shown ? null : wait, write: growing(b, h, link), note: null, steps: h('div', { class: 'live' }, stepsOf(m)) };
    if (r.shown) r.pen.write(r.m.text.slice(0, r.shown));
    e = h('div', { class: 'theirs', 'aria-busy': 'true' }, r.pen.steps, b, r.pen.wait);
    wake();
  } else e = h('div', { class: 'theirs' + (m.local ? ' own' : '') }, h('div', { class: 'rich words' }, show(m)),
    m.local ? null : h('div', { class: 'under' }, m.text ? [iconButton('copy', t('copy'), y => { P.call('copy', { text: withNote(m, withFrom(m, m.text)) }).catch(() => {}); x.buzz(); const b = y.currentTarget; b.replaceChildren(icon('tick')); setTimeout(() => b.replaceChildren(icon('copy')), 1200); }), iconButton('sound', t('readOut'), () => P.call('speak', { text: withNote(m, spoken(m.text)), lang: W.lang()[2] }).catch(() => {})), iconButton('share', t('share'), () => P.call('share', { text: withNote(m, spoken(m.text)) }).catch(() => {})),
      h('button', { type: 'button', class: 'icon', 'aria-label': t('goodAnswer'), 'aria-pressed': String(m.vote === 1), onclick: vote(m, 1) }, icon('up')), h('button', { type: 'button', class: 'icon', 'aria-label': t('badAnswer'), 'aria-pressed': String(m.vote === -1), onclick: vote(m, -1) }, icon('down'))] : null, last ? iconButton('again', t('again'), again) : null));
  nodes.set(m, e);
  return e;
}
/* one message more, or one that changed: nothing else on the page moves */
function add(m) {
  const before = c.msgs[c.msgs.length - 1]; c.msgs.push(m);
  if (!box || !box.isConnected || !x.here()) { if (box) box.stale = true; return; }
  const e = bubble(m); e.classList.add('come'); box.insertBefore(e, box.wait);
  for (const o of c.msgs.slice(-4, -1)) if (o !== m && nodes.get(o) && (o === before || o.who === 'me')) tidy(o);
  down();
}
/* "try again" and the pencil belong to the last ones only */
function tidy(o) { const e = nodes.get(o), k = c.msgs.indexOf(o); const pen = e.querySelector('.edit'), again = e.querySelector('[aria-label="' + t('again') + '"]'); if (pen && (lastAsked(c.msgs) !== o || k < c.msgs.length - 2)) pen.remove(); if (again) again.remove(); }
function redraw(m) { const old = nodes.get(m); if (!old || !old.isConnected) { if (box) box.stale = true; } else { const e = bubble(m); old.replaceWith(e); if (follow && c.msgs[c.msgs.length - 1] === m) down(); } }
/* the question that waits for its turn */
function drawNext() {
  if (!box) return;
  const r = now(), n = r && r.next;
  box.wait.replaceChildren(...(n ? [h('div', { class: 'mine next come' }, h('div', { class: 'said' }, n.pics.length ? h('div', { class: 'pics' }, n.pics.map(p => h('img', { src: p.data, alt: '' }))) : null, n.said ? h('p', {}, n.said) : null, h('small', {}, t('nextUp'))), iconButton('x', t('remove'), () => { r.next = null; drawNext(); }, 'small'))] : []));
}
/* back from another page: the same page part again, if nothing changed in between */
function thread(back) {
  if (back && box && box.of === c && !box.stale) { if (now() || box.last) wake(); return box; }
  box = h('div', { class: 'thread' }); box.of = c;
  box.append(...c.msgs.map(bubble), box.wait = h('div', { class: 'waiting' }));
  drawNext();
  return box;
}
/* following the words down ends when the person scrolls up, and begins again at the end */
let topWas = 0;
function scrolled() { const p = x.page(), up = p.scrollTop < topWas - 2; topWas = p.scrollTop; if (near()) follow = true; else if (up) follow = false; const j = document.querySelector('.jump'); if (j) j.hidden = near(); }
const jump = () => h('button', { type: 'button', class: 'jump icon', hidden: true, 'aria-label': t('toEnd'), onclick: () => { follow = true; const p = x.page(); p.scrollTo({ top: p.scrollHeight, behavior: 'smooth' }); } }, icon('end'));
const looked = () => { const e = list.find(y => y.id === c.id); if (e && e.new && x.here()) { e.new = false; listed(); } };
const head = () => looked() || h('div', { class: 'chathead' }, h('button', { type: 'button', class: 'icon chatsbutton', 'aria-label': t('chats'), title: t('chats'), onclick: chats }, icon('chats'), h('i', { hidden: !list.some(e => e.new) })), open() ? x.mini : null, h('b', {}, c.secret ? t('privateChat') : c.title || ''), open() ? null : iconButton('secret', t('privateChat'), () => fresh(!c.secret), c.secret ? 'on' : ''), iconButton('new', t('newChat'), () => fresh()));
async function pick(what) { try { const got = await P.call('pick', { what }); if (got && got.length) { pics = pics.concat(got).slice(0, 8); x.show(); if (field) field.focus(); } } catch (e) { x.tell(t('noPic')); } }
function attach() {
  if (!ready()) return ask('');
  if (!service().pictures) return x.tell(t('noEyes', service().name));
  const go = w => () => { close(); pick(w); }, close = x.sheet(h('h2', {}, t('attach')), h('div', { class: 'acts', style: 'margin:0' }, button(t('camera'), go('camera'), '', 'camera'), button(t('photo'), go('photo'), '', 'photo'), button(t('pdf'), go('pdf'), '', 'file')), h('p', { class: 'soft small' }, t('onlineWhy')));
}
/* the line to write in: +, the words, and one round button that is the microphone, "send" or "stop" */
let main = null;
function composer(typed, listen) {
  field = h('textarea', { placeholder: t('typeHere'), 'aria-label': t('typeHere'), rows: '1', enterkeyhint: 'send', autocomplete: 'off' });
  const mine = field, grow = () => { mine.style.height = 'auto'; mine.style.height = Math.min(150, mine.scrollHeight + 3) + 'px'; draft = mine.value; buttons(); };
  const go = () => { const v = mine.value.trim(); if (!v && !pics.length) return; mine.value = ''; grow(); mine.blur(); x.buzz(); if (pics.length) { talk.aloud = false; ask(v); } else typed(v); };
  mine.value = draft; mine.oninput = grow; mine.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); go(); } }; setTimeout(grow);
  main = h('button', { type: 'button', class: 'round' }); main.does = { go, listen };
  main.onclick = () => { const k = main.dataset.is; k === 'send' ? go() : k === 'stop' ? (x.buzz(), stop()) : listen(); };
  buttons();
  return h('div', { class: 'composer' }, open() ? jump() : null, pics.length ? h('div', { class: 'pics' }, pics.map((p, k) => h('span', {}, h('img', { src: p.data, alt: '' }), iconButton('x', t('remove'), () => { pics.splice(k, 1); x.show(); }))), pics[0].of > 1 ? h('small', { class: 'soft' }, t('pages', String(pics.length), String(pics[0].of))) : null) : null,
    h('div', { class: 'write' }, h('button', { type: 'button', class: 'clip', 'aria-label': t('attach'), onclick: attach }, icon('plus')), mine, main));
}
function buttons() {
  if (!main) return;
  const k = talk.ear ? 'ear' : field && field.value.trim() || pics.length ? 'send' : now() ? 'stop' : 'mic';
  if (main.dataset.is === k) return;
  main.dataset.is = k; main.setAttribute('aria-label', t({ ear: 'tapToStop', send: 'send', stop: 'tapToStop', mic: 'tapToTalk' }[k])); main.replaceChildren(icon({ ear: 'stop', send: 'send', stop: 'stop', mic: 'mic' }[k]));
}
/* what the ear has heard so far, in the line itself */
function hearing(s) { if (field && field.isConnected) { field.value = s; field.placeholder = t(talk.ear ? 'listening' : 'typeHere'); field.style.height = 'auto'; field.style.height = Math.min(150, field.scrollHeight + 3) + 'px'; } buttons(); }

/* the list of chats, with a search through all their words */
function chats() {
  const rows = h('div', { class: 'rows' }), find = h('input', { type: 'search', placeholder: t('findChat'), 'aria-label': t('findChat'), autocomplete: 'off' });
  const close = x.sheet(h('div', { class: 'head', style: 'margin:0' }, h('h2', {}, t('chats')), button(t('close'), () => close(), 'plain')), button(t('newChat'), () => { close(); fresh(); }, 'main', 'new'), list.length > 3 ? find : null, h('div', { class: 'tall' }, rows));
  const line = (e, bit) => h('div', { class: 'row' }, h('button', { type: 'button', class: 'w' + (e.new ? ' unread' : ''), onclick: () => { close(); openChat(e.id); } }, e.title || '…', h('small', {}, runs.has(e.id) ? t('writing') : bit || (day(e.at) === day(Date.now()) ? clock(e.at) : date(e.at)))), iconButton('pin', t(e.pin ? 'unpin' : 'pin'), () => { e.pin = !e.pin; listed(); fill(); }, e.pin ? 'on' : ''),
    iconButton('pen', t('rename'), () => x.write(t('rename'), e.title, s => { e.title = s; if (c.id === e.id) c.title = s; if (lately.has(e.id)) lately.get(e.id).title = s; listed(); P.call('chatLoad', { id: e.id }).then(had => had && P.call('chatSave', { id: e.id, value: JSON.stringify({ ...JSON.parse(had), title: s }) })).catch(() => {}); fill(); })), iconButton('bin', t('remove'), () => sure(t('dropChat'), t('remove'), () => { drop(e.id); fill(); })));
  const order = () => list.slice().sort((a, b) => !!b.pin - !!a.pin || b.at - a.at);
  let turn = 0;
  const fill = async () => {
    const q = find.value.trim().toLowerCase(), mine = ++turn;
    if (!q) { rows.replaceChildren(...(list.length ? order().map(e => line(e)) : [h('p', { class: 'empty' }, t('noChats'))])); return; }
    const found = [];
    for (const e of order()) {
      let bit = '';
      if (!e.title.toLowerCase().includes(q)) { const had = await P.call('chatLoad', { id: e.id }).catch(() => null); if (mine !== turn) return; const m = had && JSON.parse(had).msgs.find(y => y.text.toLowerCase().includes(q)); if (!m) continue; const s = spoken(m.text), i = Math.max(0, s.toLowerCase().indexOf(q)); bit = (i > 30 ? '…' : '') + s.slice(Math.max(0, i - 30), i + 60); }
      found.push(line(e, bit));
    }
    rows.replaceChildren(...(found.length ? found : [h('p', { class: 'empty' }, t('noChats'))]));
  };
  find.oninput = fill; fill();
}
/* the part under More */
function setup() {
  const a = ai(), s = service(), has = ready(), key = h('input', { type: 'password', 'aria-label': t('yourKey'), placeholder: t('yourKey'), autocomplete: 'off', spellcheck: 'false' }), err = h('p', { class: 'err', role: 'alert' });
  key.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); save(key.value); } };
  const seg = (label, all, is, then) => h('div', { class: 'set' }, h('span', {}, label), h('div', { class: 'seg' }, all.map(([k, n]) => h('button', { type: 'button', 'aria-pressed': String(is === k), onclick: () => { then(k); keep(); x.show(); } }, n))));
  const save = async v => { try { await P.call('aiKey', { service: a.service, key: v }); await x.look(); if (v) { note(`${s.name}: ${t('keyThere')}`); load(); } } catch (e) { err.textContent = t('keyBad'); } };
  const load = async () => { try { const r = await P.call('aiModels', { service: a.service }); if (r.status === 200) { models[a.service] = A.models(a.service, r.text); x.show(); } else { x.show(); x.tell(t({ key: 'aiKey', limit: 'aiLimit', offline: 'aiOffline', place: 'aiPlace', busy: 'aiBusy' }[A.problem(r.status, r.text)] || 'aiFailed')); } } catch (e) { x.tell(t('aiFailed')); } };
  const all = models[a.service] || [], pickModel = h('select', { 'aria-label': t('model'), onchange: e => { a.model[a.service] = e.target.value; keep(); } }, [...new Set([model(), ...all])].map(m => h('option', { value: m, selected: m === model() }, m)));
  const rules = h('textarea', { rows: '3', 'aria-label': t('rules'), placeholder: t('rulesHint'), maxlength: '1500' }); rules.value = S.rules || ''; rules.onchange = () => { setRules(rules.value.trim()); };
  const u = a.use.day === new Date().toDateString() && a.use[a.service], n = v => new Intl.NumberFormat(W.lang()[2]).format(v);
  return h('section', { id: 'ai' }, h('h2', {}, t('online')), h('div', { class: 'rows' }, seg(s.name, Object.entries(A.SERVICES).map(([k, y]) => [k, y.name]), a.service, k => { a.service = k; }),
    h('div', { class: 'set' }, h('p', { class: 'soft small' }, t('onlineWhy')), has ? [h('p', {}, t('keyThere')), button(t('keyDrop'), () => sure(t('keyDrop') + '?', t('remove'), () => save('')), 'plain')] : [h('p', { class: 'small' }, t('keyStep')), button(t('getKey'), () => link(s.key)), key, err, button(t('save'), () => save(key.value), 'main')]),
    has ? [h('div', { class: 'set' }, h('span', {}, t('model')), pickModel, all.length ? null : button(t('modelList'), load)), seg(t('effort'), [['low', t('effortLow')], ['medium', t('effortMid')], ['high', t('effortHigh')]], a.effort, k => { a.effort = k; })] : null,
    h('div', { class: 'set' }, h('span', {}, t('rules')), rules), h('p', { class: 'set soft small' }, t('usedToday', n(u ? u[0] : 0), n(u ? u[1] : 0), n(u ? Math.round(u[1] * .7) : 0)))));
}
return { drop, stale() { if (box) box.stale = true; }, ask, again, ready, open, thread, head, composer, setup, fresh, stop, say, scrolled, buttons, hearing, openChat, chat: () => c, list: () => list, busy: () => !!now(), writing: () => runs.size, erased() { for (const i of [...runs.keys(), ...lately.keys(), ...list.map(e => e.id), c.id]) gone.add(i); draft = ''; pics = []; for (const r of [...runs.values()]) { r.dropped = true; end(r, true); } list = []; lately.clear(); c = empty(); x.info().ai = {}; }, async begin() { try { const had = await P.call('load', { key: 'chats' }); if (had) list = JSON.parse(had); } catch (e) { list = []; } } };
};
})(typeof window === 'undefined' ? globalThis : window);
