/* The chats with the online AI on the screen. app.js gives it its small tools and calls page(),
 * ask() and setup(). Pictures are only kept in memory, for as long as the chat is open. */
(function (root) {
'use strict';
const A = root.JarvisAsk, G = root.JarvisGate, { rich, spoken } = root.JarvisRich;
root.JarvisChat = function (x) {
const { S, talk, h, button, icon, P, W, t, sure, keep, note, answer, id, date, clock, day } = x;
let c = empty(), list = [], now = null, pics = [], models = {}, field = null, box = null, draft = '';
function empty(secret) { return { id: id(), title: '', at: Date.now(), msgs: [], secret: !!secret }; }
const ai = () => (S.ai = Object.assign({ service: 'google', model: {}, effort: 'low', use: {} }, S.ai));
const ready = () => !!(G.ready && (x.info().ai || {})[ai().service]);
const service = () => A.SERVICES[ai().service], model = () => ai().model[ai().service] || service().model;
const web = url => P.call('web', { url }).catch(() => {});
const iconButton = (ic, label, on, kind) => h('button', { type: 'button', class: 'icon' + (kind ? ' ' + kind : ''), 'aria-label': label, title: label, onclick: on }, icon(ic));

// ------------------------------------------------------------ keeping
const listed = () => P.call('save', { key: 'chats', value: JSON.stringify(list) }).catch(() => {});
function keepChat() {
  if (c.secret || !c.msgs.some(m => !m.local)) return;
  c.at = Date.now();
  const e = list.find(y => y.id === c.id), about = { id: c.id, title: c.title, at: c.at };
  if (e) Object.assign(e, about); else list.unshift(about);
  listed();
  P.call('chatSave', { id: c.id, value: JSON.stringify({ ...c, msgs: c.msgs.filter(m => !m.local).map(({ pics: p, ...m }) => p && p.length ? { ...m, had: p.length } : m) }) }).catch(() => {});
}
async function openChat(i) { stop(); try { const had = await P.call('chatLoad', { id: i }); if (had) { c = JSON.parse(had); talk.you = talk.says = ''; talk.acts = []; } } catch (e) { return; } pics = []; x.show(); down(true); }
function fresh(secret) { stop(); c = empty(secret); pics = []; draft = ''; talk.you = talk.says = ''; talk.acts = []; talk.wait = null; x.show(); }
function drop(i) { list = list.filter(y => y.id !== i); listed(); P.call('chatDrop', { id: i }).catch(() => {}); if (c.id === i) c = empty(); }

// ------------------------------------------------------------ asking
function stop() { if (now) { now.cut = true; P.call('aiStop', { ask: now.id }).catch(() => {}); now.end(); } }
const refuse = (said, why) => { if (!open()) { talk.you = said; answer(t(why), { mood: 'warn', after: 'warn' }); return; } c.msgs.push({ who: 'me', text: said, local: true }, { who: 'ai', text: t(why), local: true }); x.show(); down(); x.mood('warn'); if (S.voice && talk.aloud) P.call('speak', { text: t(why), lang: W.lang()[2] }).catch(() => {}); };
const open = () => c.msgs.length > 0;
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
  if (now) stop();
  talk.you = talk.says = ''; talk.acts = [];
  c.msgs = c.msgs.filter(m => !m.local);
  c.msgs.push({ who: 'me', text: said, at: Date.now(), pics: sent });
  if (!c.title) c.title = A.title(said || t('photo'));
  run();
}
/* the last look at everything that goes along, whoever wrote it and whenever: '' or the text that says why not */
function held(msgs) {
  if (rulesHeld(S.rules)) return 'rulesHeld';
  for (const m of msgs) if (m.who === 'me' && !m.local) { if (G.why(m.text)) return 'aiHeld'; if (G.person(m.text)) return 'aiPerson'; }
  return '';
}
/* the last question was about a medical fact: the warning stands there from the first word */
const asked = msgs => { const q = msgs.filter(m => m.who === 'me' && !m.local).pop(); return !!q && G.fact(q.text); };
const rulesHeld = r => !!r && (!!G.why(r) || r.split('\n').some(s => !!G.why(s) || G.person(s)));
/* the person's own rules go along with every question, so they pass the gate too; false when they don't */
function setRules(r) { if (rulesHeld(r)) { x.tell(t('rulesHeld')); return false; } S.rules = r; keep(); return true; }
async function run(plain) {
  const no = held(c.msgs);
  if (no) { c.msgs.push({ who: 'ai', text: t(no), local: true }); x.show(); down(); x.mood('warn'); return; }
  const m = { who: 'ai', text: '', at: Date.now(), check: asked(c.msgs) }, a = ai(), r = A.reader(), chat = c; const health = c.msgs.some(y => y.who === 'me' && G.health(y.text));
  c.msgs.push(m); keepChat();
  let rest = '', over = false, drawn = 0, fault = '';
  const me = now = { id: id(), m, cut: false, end() { if (over) return; over = true; if (now === me) now = null; finish(); } };
  const paint = () => { drawn = 0; if (c === chat && m.at && box && box.isConnected) { const e = box.querySelector('[data-now]'); if (e) { const at = near(); e.replaceChildren(...show(m, true)); if (at) down(); } } };
  me.hear = line => {
    if (over) return;
    const more = r.feed(line); if (!more) return;
    m.text += more; rest += more;
    const [done, left] = A.sentences(rest); rest = left;
    if (!m.check && done.some(states)) m.check = true;  // a dose, a treatment, a normal value: it stays, with a warning under it
    if (!drawn) drawn = requestAnimationFrame(paint);
  };
  const states = G.walker(health);
  const finish = () => {
    if (states(rest)) m.check = true;
    if (r.use) count(r.use);
    if (me.cut) m.end = 'cutShort'; else if (fault) m.end = fault; else if (r.end === 'length') m.end = 'tooLong';
    if (!m.text && me.cut) chat.msgs.pop();
    if (c === chat) { keepChat(); x.show(); if (near()) down(); }
    x.mood(fault ? 'warn' : m.end ? 'hello' : 'done'); const aloud = withNote(m, spoken(m.text).slice(0, 1500));
    if (S.voice && talk.aloud && m.text && !me.cut) P.call('speak', { text: aloud, lang: W.lang()[2] }).then(() => x.mood('hello'), () => {}); else setTimeout(() => { if (!now) x.mood('hello'); }, 1800);
  };
  x.show(); down(true); x.mood('think');
  let got;
  try { got = await P.call('aiAsk', { ask: me.id, service: a.service, body: JSON.stringify(A.body(chat.msgs.slice(0, -1), { service: a.service, model: model(), effort: a.effort, plain, lang: S.lang, name: chat.secret || G.why(S.name) ? '' : S.name, rules: S.rules || '', date: date(Date.now()) + ' ' + new Date().getFullYear() })) }); }
  catch (e) { got = { status: e.message === 'no_key' ? 401 : 0, text: '' }; }
  if (over) return;
  const bad = r.bad || (got.status === 200 ? (m.text ? '' : 'failed') : A.problem(got.status, got.text));
  if (bad === 'effort' && !plain) { over = true; now = null; chat.msgs.pop(); return run(true); }
  if (bad && !(bad === 'offline' && m.text)) { fault = { key: 'aiKey', limit: 'aiLimit', model: 'aiModel', big: 'aiBig', offline: 'aiOffline', busy: 'aiBusy', place: 'aiPlace' }[bad] || 'aiFailed'; m.bad = true; } else if (bad) me.cut = true;
  me.end();
}
function count(u) { const d = new Date().toDateString(), k = ai().service, a = ai().use; if (a.day !== d) S.ai.use = { day: d }; const y = S.ai.use[k] = S.ai.use[k] || [0, 0]; y[0]++; y[1] += u.in + u.out; keep(); }
function again() { const last = c.msgs[c.msgs.length - 1]; if (now || !last) return; if (last.who === 'ai') c.msgs.pop(); if (c.msgs.length) run(); }
P.on('ai', y => { if (now && y.ask === now.id) now.hear(y.line); });

// ------------------------------------------------------------ the screen
const near = () => { const p = x.page(); return p.scrollHeight - p.scrollTop - p.clientHeight < 140; };
const down = hard => setTimeout(() => { const p = x.page(); p.scrollTo({ top: p.scrollHeight, behavior: hard ? 'auto' : 'smooth' }); }, 30);
const ended = s => s.replace(/\S+$/, '');  // without the word that is still being written: "500 m" may become "500 mg"
const withNote = (m, s) => m.check ? s + '\n\n' + t('checkFacts') : s;  // the warning goes where the answer goes
function show(m, live) {
  const text = live ? ended(m.text) : m.text, out = rich(text, h, web);
  if (live && !text.trim()) out.push(h('p', { class: 'soft wait' }, t('thinking'), h('i', {}), h('i', {}), h('i', {})));
  if (m.check && text.trim()) out.push(h('p', { class: 'warnline' }, t('checkFacts')));
  if (m.end) out.push(h('p', { class: m.end === 'cutShort' || m.end === 'tooLong' ? 'soft small' : 'warnline' }, t(m.end)));
  return out;
}
const vote = (m, v) => () => { m.vote = m.vote === v ? 0 : v; keepChat(); x.show(); if (m.vote === -1) x.write(t('whatBetter'), '', s => { setRules(((S.rules || '').trim() + '\n' + s).trim()); x.show(); }); };
function bubble(m, k) {
  const last = k === c.msgs.length - 1, live = !!now && now.m === m;
  if (m.who === 'me') return h('div', { class: 'mine' }, h('div', { class: 'said' }, (m.pics || []).length ? h('div', { class: 'pics' }, m.pics.map(p => h('img', { src: p, alt: '' }))) : m.had ? h('small', {}, t('picGone', String(m.had))) : null, m.text ? h('p', {}, m.text) : null),
    !m.local && !now && k >= c.msgs.length - 2 ? iconButton('pen', t('edit'), () => { draft = m.text; c.msgs = c.msgs.slice(0, k); if (!k) c.title = ''; x.show(); if (field) field.focus(); }, 'small') : null);
  return h('div', { class: 'theirs' }, h('div', live ? { class: 'rich', 'data-now': '', 'aria-live': 'off' } : { class: 'rich' }, show(m, live)),
    live || m.local ? null : h('div', { class: 'under' }, m.text ? [iconButton('copy', t('copy'), e => { P.call('copy', { text: withNote(m, m.text) }).catch(() => {}); const b = e.currentTarget; b.replaceChildren(icon('tick')); setTimeout(() => b.replaceChildren(icon('copy')), 1200); }), iconButton('sound', t('readOut'), () => P.call('speak', { text: withNote(m, spoken(m.text)), lang: W.lang()[2] }).catch(() => {})), iconButton('share', t('share'), () => P.call('share', { text: withNote(m, spoken(m.text)) }).catch(() => {})),
      h('button', { type: 'button', class: 'icon', 'aria-label': t('goodAnswer'), 'aria-pressed': String(m.vote === 1), onclick: vote(m, 1) }, icon('up')), h('button', { type: 'button', class: 'icon', 'aria-label': t('badAnswer'), 'aria-pressed': String(m.vote === -1), onclick: vote(m, -1) }, icon('down'))] : null, last ? iconButton('again', t('again'), again) : null));
}
function thread() { box = h('div', { class: 'thread' }, c.msgs.map(bubble)); return box; }
const head = () => h('div', { class: 'chathead' }, iconButton('chats', t('chats'), chats), open() ? x.mini : null, h('b', {}, c.secret ? t('privateChat') : c.title || ''), c.secret && !open() ? null : iconButton('secret', t('privateChat'), () => fresh(!c.secret), c.secret ? 'on' : ''), iconButton('new', t('newChat'), () => fresh()));
async function pick(what) { try { const got = await P.call('pick', { what }); if (got && got.length) { pics = pics.concat(got).slice(0, 8); x.show(); if (field) field.focus(); } } catch (e) { x.tell(t('noPic')); } }
function attach() {
  if (!ready()) return ask('');
  if (!service().pictures) return x.tell(t('noEyes', service().name));
  const go = w => () => { close(); pick(w); }, close = x.sheet(h('h2', {}, t('attach')), h('div', { class: 'acts', style: 'margin:0' }, button(t('camera'), go('camera'), '', 'camera'), button(t('photo'), go('photo'), '', 'photo'), button(t('pdf'), go('pdf'), '', 'file')), h('p', { class: 'soft small' }, t('onlineWhy')));
}
/* the line to write in, with the paper clip, send and stop */
function composer(typed) {
  field = h('textarea', { placeholder: t('typeHere'), 'aria-label': t('typeHere'), rows: '1', enterkeyhint: 'send', autocomplete: 'off' });
  const mine = field, grow = () => { mine.style.height = 'auto'; mine.style.height = Math.min(150, mine.scrollHeight + 3) + 'px'; draft = mine.value; };
  const go = () => { const v = mine.value.trim(); if (!v && !pics.length) return; mine.value = ''; grow(); mine.blur(); if (pics.length) { talk.aloud = false; ask(v); } else typed(v); };
  mine.value = draft; mine.oninput = grow; mine.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); go(); } }; setTimeout(grow);
  return h('div', { class: 'composer' }, pics.length ? h('div', { class: 'pics' }, pics.map((p, k) => h('span', {}, h('img', { src: p.data, alt: '' }), iconButton('x', t('remove'), () => { pics.splice(k, 1); x.show(); }))), pics[0].of > 1 ? h('small', { class: 'soft' }, t('pages', String(pics.length), String(pics[0].of))) : null) : null,
    h('div', { class: 'write' }, h('button', { type: 'button', class: 'clip', 'aria-label': t('attach'), onclick: attach }, icon('plus')), mine, now ? h('button', { type: 'button', class: 'halt', 'aria-label': t('tapToStop'), onclick: stop }, icon('stop')) : h('button', { type: 'button', 'aria-label': t('send'), onclick: go }, icon('send'))));
}
/* the list of chats, with a search through all their words */
function chats() {
  const rows = h('div', { class: 'rows' }), find = h('input', { type: 'search', placeholder: t('findChat'), 'aria-label': t('findChat'), autocomplete: 'off' });
  const close = x.sheet(h('div', { class: 'head', style: 'margin:0' }, h('h2', {}, t('chats')), button(t('close'), () => close(), 'plain')), button(t('newChat'), () => { close(); fresh(); }, 'main', 'new'), list.length > 3 ? find : null, h('div', { class: 'tall' }, rows));
  const line = (e, bit) => h('div', { class: 'row' }, h('button', { type: 'button', class: 'w', onclick: () => { close(); openChat(e.id); } }, e.title || '…', h('small', {}, bit || (day(e.at) === day(Date.now()) ? clock(e.at) : date(e.at)))), iconButton('pin', t(e.pin ? 'unpin' : 'pin'), () => { e.pin = !e.pin; listed(); fill(); }, e.pin ? 'on' : ''),
    iconButton('pen', t('rename'), () => x.write(t('rename'), e.title, s => { e.title = s; if (c.id === e.id) c.title = s; listed(); P.call('chatLoad', { id: e.id }).then(had => had && P.call('chatSave', { id: e.id, value: JSON.stringify({ ...JSON.parse(had), title: s }) })).catch(() => {}); fill(); })), iconButton('bin', t('remove'), () => sure(t('dropChat'), t('remove'), () => { drop(e.id); fill(); })));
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
    h('div', { class: 'set' }, h('p', { class: 'soft small' }, t('onlineWhy')), has ? [h('p', {}, t('keyThere')), button(t('keyDrop'), () => sure(t('keyDrop') + '?', t('remove'), () => save('')), 'plain')] : [h('p', { class: 'small' }, t('keyStep')), button(t('getKey'), () => web(s.key)), key, err, button(t('save'), () => save(key.value), 'main')]),
    has ? [h('div', { class: 'set' }, h('span', {}, t('model')), pickModel, all.length ? null : button(t('modelList'), load)), seg(t('effort'), [['low', t('effortLow')], ['medium', t('effortMid')], ['high', t('effortHigh')]], a.effort, k => { a.effort = k; })] : null,
    h('div', { class: 'set' }, h('span', {}, t('rules')), rules), h('p', { class: 'set soft small' }, t('usedToday', n(u ? u[0] : 0), n(u ? u[1] : 0), n(u ? Math.round(u[1] * .7) : 0)))));
}
return { ask, ready, open, thread, head, composer, setup, fresh, stop, chat: () => c, busy: () => !!now, erased() { list = []; c = empty(); x.info().ai = {}; }, async begin() { try { const had = await P.call('load', { key: 'chats' }); if (had) list = JSON.parse(had); } catch (e) { list = []; } } };
};
})(typeof window === 'undefined' ? globalThis : window);
