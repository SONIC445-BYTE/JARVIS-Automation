/* JARVIS on the phone: the screens and what happens after an order was understood.
 * Everything heard, typed or sent by the PC is put on the page as text, never as HTML:
 * this page can reach the phone (native.js). */
(function () {
'use strict';
const U = JarvisUnderstand, W = JarvisWords, P = JarvisNative, t = W.t;
const $ = id => document.getElementById(id);
const S = { lang: 'en', name: '', voice: true, started: false, reminders: [], todo: [], notes: [], log: [], pc: null, rules: '', ai: null, look: 'dark', size: 1 };
const talk = { you: '', says: '', acts: [], two: false, wait: null, ear: false, aloud: false };
const pc = { up: false, trying: false, mood: 'sleep', text: '', ask: null, jobs: [], problem: '', code: '', address: '' };
let tab = 'talk', info = {}, view = null;

// ------------------------------------------------------------------ small tools
function h(tag, about, ...kids) {
  const e = document.createElement(tag);
  for (const k in about || {}) {
    const v = about[k];
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'value') e.value = v; else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}
const ICON = {
  next: 'M9 6l6 6-6 6', back: 'M15 6l-6 6 6 6', full: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', think: 'M9 17.500h6M10 20.500h4M12 3a6 6 0 0 0-3.500 10.900c.4.3.5.7.5 1.100h6c0-.4.1-.8.5-1.100A6 6 0 0 0 12 3z',
  end: 'M12 5v14M6 13l6 6 6-6', search: 'M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500L20.500 20.500', page: 'M4 4.500h16v15H4zM4 9h16M7 6.800h.5M10 6.800h.5', hand: 'M8 12V6a1.500 1.500 0 0 1 3 0v5M11 10.500V4.500a1.500 1.500 0 0 1 3 0v6M14 11V6.500a1.500 1.500 0 0 1 3 0V14a6.500 6.500 0 0 1-12 3.500L3.500 14a1.500 1.500 0 0 1 2.500-1.500L8 15', undo: 'M4 10h10a5.500 5.500 0 0 1 0 11H9M4 10l4.500-4.500M4 10l4.500 4.500', mic: 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21', stop: 'M7 7h10v10H7z', send: 'M4 12h15M13 6l6 6-6 6', day: 'M5 5h14v15H5zM5 10h14M9 3v4M15 3v4', pc: 'M3 5h18v11H3zM9 20h6M12 16v4', more: 'M4 7h16M4 12h16M4 17h16',
  call: 'M6 3h3l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3A15 15 0 0 1 3 6a3 3 0 0 1 3-3z', msg: 'M4 5h16v11H9l-5 4z', bin: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13', tick: 'M5 12.5l4.5 4.5L19 7.5', sound: 'M4 9.5v5h4l5 4v-13l-5 4zM16.5 9a4 4 0 0 1 0 6', plus: 'M12 5v14M5 12h14',
  chats: 'M4 5h16v11H9l-5 4zM8 9h8M8 12.5h5', new: 'M11 4.500H4.500v15h15V13M18.700 2.800l2.500 2.500L12.500 14l-3.300.800.800-3.300z', pen: 'M4 20h4L19.5 8.5l-4-4L4 16z', secret: 'M3 11h18M6 11l1.5-6h9L18 11M7 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM17 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM9.5 17h5', copy: 'M9 9h11v11H9zM15 9V4H4v11h5', share: 'M12 15V3M8 7l4-4 4 4M5 12v8h14v-8', up: 'M7 21V10l4-7c1.7 0 2.5 1 2.2 2.6L12.5 9H19c1 0 1.7 1 1.4 2l-2 8c-.2 1.2-1 2-2.2 2zM3 10h4v11H3z', down: 'M17 3v11l-4 7c-1.7 0-2.5-1-2.2-2.6l.7-3.4H5c-1 0-1.7-1-1.4-2l2-8C5.800 3.800 6.600 3 7.800 3zM21 14h-4V3h4z', again: 'M20 12a8 8 0 1 1-2.500-5.800M20 3v5h-5', pin: 'M9 3h6l-1 6 4 4H6l4-4zM12 13v8', x: 'M6 6l12 12M18 6L6 18', camera: 'M4 8h4l1.500-3h5L16 8h4v11H4zM12 10a3.200 3.200 0 1 0 0 6.400 3.200 3.200 0 0 0 0-6.400z', photo: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.5', file: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3.5 2', app: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', list: 'M9 6h11M9 12h11M9 18h11M4 6h.5M4 12h.5M4 18h.5', phone: 'M7 2.5h10v19H7zM11 18.5h2', sum: 'M6 3.5h12v17H6zM9 7.5h6M9 12h.5M12 12h.5M15 12h.5M9 16h.5M12 16h.5M15 16h.5', eye: 'M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z' };
function icon(name) { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'i'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', ICON[name]); s.append(p); return s; }
const button = (label, on, kind, ic) => h('button', { type: 'button', class: kind || '', onclick: on }, ic ? icon(ic) : null, h('span', {}, label));
const id = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
const keep = () => P.call('save', { key: 'state', value: JSON.stringify(S) }).catch(() => {});
/* what is done in a private chat isn't written down */
function note(text, secret = tab === 'talk' && chat.chat().secret) { if (secret) return; S.log.unshift({ at: Date.now(), text }); S.log.length = Math.min(S.log.length, 200); keep(); }
const tag = () => W.lang()[2];
const day = ms => new Date(ms).setHours(0, 0, 0, 0);
const digits = s => S.lang === 'bn' ? s.replace(/\d/g, d => String.fromCharCode(0x9E6 + +d)) : s;
function clock(ms, at) {  // "5:30 pm", "शाम 5:30 बजे", "বিকেল ৫:৩০"
  const d = new Date(ms), H = d.getHours(), m = d.getMinutes(), short = (H % 12 || 12) + (m ? ':' + String(m).padStart(2, '0') : '');
  if (S.lang === 'en') return `${short} ${H < 12 ? 'am' : 'pm'}`;
  const part = S.lang === 'hi' ? (H < 4 || H >= 20 ? 'रात' : H < 12 ? 'सुबह' : H < 16 ? 'दोपहर' : 'शाम') : (H < 4 || H >= 20 ? 'রাত' : H < 12 ? 'সকাল' : H < 16 ? 'দুপুর' : H < 18 ? 'বিকেল' : 'সন্ধ্যা');
  return S.lang === 'hi' ? `${part} ${short} बजे` : `${part} ${digits(short)}${m ? (at ? '-এ' : '') : at ? 'টায়' : 'টা'}`;
}
const date = ms => new Intl.DateTimeFormat(tag(), { weekday: 'long', day: 'numeric', month: 'long' }).format(ms);
function whenIs(ms) { const n = Math.round((day(ms) - day(Date.now())) / 864e5); return n === 0 ? t('today', clock(ms, true)) : n === 1 ? t('tomorrow', clock(ms, true)) : t('onDay', date(ms), clock(ms, true)); }
const howLong = s => digits([[Math.floor(s / 3600), 'hour'], [Math.floor(s % 3600 / 60), 'minute'], [s % 60, 'second']].filter(x => x[0]).map(([n, u]) => new Intl.NumberFormat(tag(), { style: 'unit', unit: u, unitDisplay: 'long' }).format(n)).join(' '));

// ------------------------------------------------------------------ reminders
const PERIOD = { day: 1, week: 7 };
function due(r) { if (!r.every || r.at > Date.now()) return r.at; const d = new Date(r.at); while (d.getTime() <= Date.now()) d.setDate(d.getDate() + PERIOD[r.every]); return d.getTime(); }
const coming = () => S.reminders.filter(r => r.every || r.at > Date.now()).sort((a, b) => due(a) - due(b));
function remind(at, text, every, secret) {
  const r = { id: id(), at, text, every: every || '' };
  S.reminders = coming(); S.reminders.push(r); keep();
  P.call('remind', r).catch(() => {});
  note(`${t('reminders')}: ${text}, ${whenIs(at)}`, secret);
  return (every ? t(every === 'day' ? 'everyDay' : 'everyWeek') + ', ' : '') + whenIs(at);
}
function brief() {
  const H = new Date().getHours(), name = S.name ? (S.lang === 'en' ? ', ' : ' ') + S.name : '', now = coming().filter(r => day(due(r)) === day(Date.now())), todo = S.todo.filter(x => !x.done);
  return [t(H < 12 ? 'goodMorning' : H < 17 ? 'goodDay' : 'goodEvening', name), t('briefDate', date(Date.now())), now.length ? t('briefRem', now.map(r => `${clock(due(r))} ${r.text}`).join('; ')) : t('briefNoRem'), todo.length ? t('briefTodo', todo.map(x => x.text).join(', ')) : t('briefNoTodo')].join(' ');
}

// ------------------------------------------------------------------ talking
let turn = 0;
function answer(text, o) {
  o = o || {};
  Object.assign(talk, { says: text, acts: o.acts || [], two: !!o.two, wait: o.wait || null, ear: false });
  if (tab !== 'talk') { tab = 'talk'; draw(); }
  if (chat.open()) { chat.say(talk.you, text, o); drawTalk(); } else drawTalk();
  Robot.mood(o.mood || 'speak');
  const mine = ++turn;
  const end = () => { if (mine !== turn || talk.ear) return; if (o.wait && talk.aloud) listen(); else Robot.mood(o.after || (o.wait || talk.acts.length ? 'ask' : 'hello')); };
  if (S.voice && talk.aloud && !o.silent) P.call('speak', { text, lang: tag() }).then(end, end); else setTimeout(end, o.mood === 'done' ? 1800 : 900);
}
const good = (text, o) => answer(text, Object.assign({ mood: 'done' }, o));
const bad = (text, o) => answer(text, Object.assign({ mood: 'failed' }, o));
async function listen() {
  if (talk.ear) { P.call('stopListening').catch(() => {}); return; }
  P.call('hush').catch(() => {}); buzz();
  turn++; talk.ear = true; talk.aloud = true; talk.you = ''; if (!talk.wait) { talk.says = t('listening'); talk.acts = []; }
  if (tab !== 'talk') { tab = 'talk'; draw(); }
  drawTalk(); chat.hearing(''); Robot.mood('listen');
  try { const said = await P.call('listen', { lang: tag() }); talk.ear = false; chat.hearing(''); said && said.trim() ? order(said) : bad(t('notHeard'), { silent: true }); } catch (e) { talk.ear = false; chat.hearing(''); bad(t({ no_permission: 'noMic', no_ear: 'noEar' }[e.message] || 'notHeard'), { silent: true }); }
}
function order(said) {
  const asks = chat.asks() && !talk.wait && U.understand(said).do;  // JARVIS has asked something first: this is the answer, unless it is an order for the phone
  if (asks === 'stop') return chat.stop();
  if (['unknown', 'nothing', 'answer', 'search'].includes(asks)) return void chat.reply(said);
  const wait = talk.wait; talk.wait = null; talk.you = said; talk.acts = []; talk.turn = id();
  const x = U.understand(said);
  if (wait && x.do === 'stop') return answer(t('okNot'));
  if (wait && (wait.any || ['unknown', 'nothing', 'answer'].includes(x.do))) return wait.then(said);
  if (chat.ready() && (JarvisAsk.open(x, said) || (JarvisAsk.mixed(x, said) || JarvisAsk.lookUp(x, said)) && navigator.onLine !== false && !JarvisGate.why(said) && !JarvisGate.person(said))) return chat.ask(said);  // what may not go out is still understood as far as the phone can
  const f = DO[x.do] || DO.unknown;
  Promise.resolve().then(() => f(x)).catch(e => bad(t(e.message === 'no_permission' ? 'noContacts' : 'failed')));
}
const typed = said => { talk.aloud = false; P.call('hush').catch(() => {}); order(said); };
const time = said => { const x = U.when(said); if (x.at) return x.at; const y = U.when('at ' + said); return y.at; };

/* the person called `who`: a number, or somebody from the contacts */
async function people(who) {
  if (/^[+\d][\d\s-]{4,}$/.test(who)) return [{ name: who, number: who }];
  const all = await P.call('contacts', { who }), fit = all.map(c => [U.fits(c.name, who), c]).filter(x => x[0]), best = Math.max(0, ...fit.map(x => x[0]));
  const few = []; fit.filter(x => x[0] === best).forEach(([, c]) => { if (!few.some(o => o.number.replace(/\D/g, '').slice(-10) === c.number.replace(/\D/g, '').slice(-10))) few.push(c); });
  return few;
}
async function person(who, then) {
  const few = await people(who);
  if (!few.length) return bad(t('noPerson', who));
  if (few.length === 1) return then(few[0]);
  answer(t('whichPerson'), { mood: 'ask', after: 'ask', acts: few.slice(0, 5).map(c => [`${c.name}, ${c.number}`, () => then(c), '', 'phone']) });
}
function message(c, text, by) {
  const go = via => () => P.call('message', { number: c.number, text, via }).then(() => { note(t('msgTo', c.name)); good(t('msgReady', c.name)); }, () => bad(t('failed')));
  const w = [t('byWhatsapp'), go('whatsapp'), by === 'whatsapp' ? 'main' : '', 'msg'], s = [t('bySms'), go('sms'), by === 'sms' ? 'main' : '', 'msg'];
  answer(`${t('msgTo', c.name)}: “${text}”`, { mood: 'ask', after: 'ask', acts: by === 'whatsapp' ? [w, s] : [s, w] });
}
async function appsLike(name) { const fit = (await P.call('apps')).map(a => [U.fits(a.label, name), a]).filter(y => y[0]), best = Math.max(0, ...fit.map(y => y[0])); return fit.filter(y => y[0] === best).map(y => y[1]); }
const listOf = what => what === 'reminders' ? coming().map(r => `${whenIs(due(r))}: ${r.text}`) : what === 'notes' ? S.notes.map(n => n.text) : S.todo.filter(y => !y.done).map(y => y.text);
const site = (where, q) => ({ google: 'https://www.google.com/search?q=', youtube: 'https://www.youtube.com/results?search_query=', maps: 'https://www.google.com/maps/search/?api=1&query=', store: 'https://play.google.com/store/search?q=' }[where] + encodeURIComponent(q));

const DO = {
  nothing: () => bad(t('notHeard')), unknown: () => chat.ask(talk.you), stop: () => { P.call('hush').catch(() => {}); answer(t('stopped'), { silent: true }); },
  hello: () => answer(t('hello', S.name ? (S.lang === 'en' ? ', ' : ' ') + S.name : '')), who: () => answer(t('who')), night: () => answer(t('night'), { after: 'sleep' }), help: () => answer(t('help')), held: () => answer(t('held'), { mood: 'warn', after: 'warn' }),
  brief: () => answer(brief()),
  remind(x) {
    if (!x.text) return answer(t('remindWhat'), { mood: 'ask', wait: { any: true, then: said => DO.remind({ ...x, text: said }) } });
    if (!x.at) return answer(t('remindWhen'), { mood: 'ask', wait: { any: true, then: said => { const at = time(said); at ? DO.remind({ ...x, at }) : bad(t('noTime'), { wait: { any: true, then: again => { const b = time(again); b ? DO.remind({ ...x, at: b }) : bad(t('noTime')); } } }); } } });
    good(t('remindSet', x.text, remind(x.at, x.text, x.every)));
    if (!info.notify) P.call('ask', { what: 'notify' }).then(ok => { info.notify = ok; }).catch(() => {});
  },
  async alarm(x) {
    if (!x.at) return answer(t('alarmWhen'), { mood: 'ask', wait: { any: true, then: said => { const at = time(said); at ? DO.alarm({ ...x, at }) : bad(t('noTime')); } } });
    if (x.at - Date.now() > 864e5) return answer(t('alarmFar', whenIs(x.at)), { mood: 'ask', two: true, acts: [[t('yes'), () => DO.remind({ at: x.at, text: x.text || t('wakeUp') }), 'main'], [t('no'), () => answer(t('okNot'))]] });
    const d = new Date(x.at);
    try { await P.call('alarm', { hour: d.getHours(), minute: d.getMinutes(), text: x.text }); } catch (e) { return bad(t('noClock')); }
    note(t('alarmSet', whenIs(x.at))); good(t('alarmSet', whenIs(x.at)));
  },
  async timer(x) {
    if (!x.seconds) return answer(t('timerLong'), { mood: 'ask', wait: { any: true, then: said => { const y = U.understand(said + ' timer'); y.seconds ? DO.timer(y) : bad(t('noTime')); } } });
    try { await P.call('timer', { seconds: x.seconds }); } catch (e) { return bad(t('noClock')); }
    note(t('timerSet', howLong(x.seconds))); good(t('timerSet', howLong(x.seconds)));
  },
  clock: () => P.call('clock').then(() => answer(t('clockOpen')), () => bad(t('noClock'))),
  async open(x) {
    const few = await appsLike(x.app);
    const go = a => { note(t('opening', a.label)); good(t('opening', a.label)); setTimeout(() => P.call('launch', { id: a.id }).catch(() => bad(t('failed'))), S.voice && talk.aloud ? 900 : 250); };
    if (!few.length) return bad(t('noApp', U.latin(x.app)), { acts: [['Play Store', () => P.call('web', { url: site('store', U.latin(x.app)) })], chat.ready() ? [t('askAi'), () => chat.ask(talk.you)] : null].filter(Boolean) });
    if (few.length === 1) return go(few[0]);
    answer(t('whichApp'), { mood: 'ask', after: 'ask', acts: few.slice(0, 5).map(a => [a.label, () => go(a), '', 'app']) });
  },
  search(x) { note(`${t('searching')} ${x.text}`); answer(t('searching')); setTimeout(() => P.call('web', { url: site(x.where, x.text) }).catch(() => bad(t('failed'))), 300); },
  call: x => person(x.who, c => P.call('dial', { number: c.number }).then(() => { note(t('callReady', c.name)); good(t('callReady', c.name)); })),
  async message(x) {
    let who = x.who, text = x.text;
    if (x.words) {  // "text rahul i am late": the longest beginning that is somebody
      const w = x.words.split(' '), all = await P.call('contacts', { who: w[0] });
      const n = [3, 2, 1].find(k => k <= w.length && all.some(c => U.fits(c.name, w.slice(0, k).join(' ')) > 1)) || (all.some(c => U.fits(c.name, w[0])) ? 1 : w.length);
      who = w.slice(0, n).join(' '); text = w.slice(n).join(' ');
    }
    return person(who, c => text ? message(c, text, x.by) : answer(t('msgWhat', c.name), { mood: 'ask', wait: { any: true, then: said => message(c, said, x.by) } }));
  },
  note(x) { S.notes.unshift({ id: id(), text: x.text, at: Date.now() }); keep(); note(`${t('notes')}: ${x.text}`); good(t('noted')); },
  todo(x) { S.todo.push({ id: id(), text: x.text, done: false }); keep(); note(t('listed', x.text)); good(t('listed', x.text)); },
  show(x) {
    const list = listOf(x.what);
    answer(list.length ? `${t(x.what)}: ${list.slice(0, 5).join('; ')}` : t('nothingYet'), { acts: [[t('day'), () => { tab = 'day'; draw(); }]] });
  },
  torch: x => P.call('torch', { on: x.on }).then(() => good(t(x.on ? 'torchOn' : 'torchOff')), () => bad(t('noTorch'))),
  volume: x => P.call('volume', x).then(v => good(t('volumeAt', digits(String(v))))),
  battery: () => P.call('battery').then(b => answer(t('batteryAt', digits(String(b.percent))) + (b.charging ? ' ' + t('charging') : ''))),
  camera: () => P.call('camera').then(() => answer(t('hereYouAre'))), settings: x => P.call('settings', { what: x.what }).then(() => answer(t('switchYourself'))),
  time: () => answer(t('timeIs', clock(Date.now()))), date: x => answer(t('dateIs', date(x.at || Date.now()))),
  answer: x => x.kind === 'none' ? bad(t('noSum')) : answer(x.kind === 'unit' ? t('unitIs', digits(x.from), digits(x.value), x.unit) : t('sumIs', digits(x.value))),
  pcstatus: () => { if (!S.pc) return DO.pc({}); tab = 'pc'; draw(); },
  async pc(x) {
    if (x.want && x.want.do === 'remind' && !U.english(x.want)) return bad(t('pcTooFar'));
    if (!S.pc) return bad(t('pcNone'), { acts: [[t('pair'), () => { tab = 'pc'; draw(); }, 'main', 'pc']] });
    if (!pc.up) await connect();
    if (!pc.up) return bad(t('pcAway', S.pc));
    tell(x.order === 'stop' ? { stop: true } : { order: x.order });
    answer(t('pcSent', x.order), { mood: 'work', acts: [[t('pc'), () => { tab = 'pc'; draw(); }, '', 'pc']] });
  }
};

// ------------------------------------------------------------ jobs that the AI in a chat names
/* k is one of ask.js, TOOLS; every detail is checked here, because a model can write anything. put() shows how it
 * went: {text, ok}, or a question with buttons. Calls, messages and the PC always wait for the person's tap. */
const clean = (v, most) => (['string', 'number'].includes(typeof v) ? String(v) : '').replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, most || 300);
const wanted = v => { if (!v) throw new Error('failed'); return v; };
const JOBS = {
  set_reminder(a, secret) {
    const m = /^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)/.exec(clean(a.time)), at = m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5]).getTime() : 0, words = wanted(clean(a.text));
    if (!at || at < Date.now() - 6e4 || at > Date.now() + 4e11) throw new Error('noTime');
    if (!info.notify) P.call('ask', { what: 'notify' }).then(ok => { info.notify = ok; }).catch(() => {});
    return t('remindSet', words, remind(Math.max(at, Date.now() + 2000), words, ['day', 'week'].includes(a.repeat) ? a.repeat : '', secret));
  },
  async set_alarm(a) {
    const m = /^(\d{1,2}):(\d\d)/.exec(clean(a.time)); if (!m || m[1] > 23 || m[2] > 59) throw new Error('noTime');
    const d = new Date(); d.setHours(+m[1], +m[2], 0, 0); if (d <= Date.now()) d.setDate(d.getDate() + 1);
    try { await P.call('alarm', { hour: +m[1], minute: +m[2], text: clean(a.label, 80) }); } catch (e) { throw new Error('noClock'); }
    return t('alarmSet', whenIs(d.getTime()));
  },
  async set_timer(a) { const s = Math.round(+a.seconds); if (!(s >= 1 && s <= 86400)) throw new Error('noTime'); try { await P.call('timer', { seconds: s }); } catch (e) { throw new Error('noClock'); } return t('timerSet', howLong(s)); },
  async open_app(a) {
    const name = wanted(clean(a.name, 60)), few = await appsLike(name), go = y => { setTimeout(() => P.call('launch', { id: y.id }).catch(() => toast(t('failed'))), 500); return t('opening', y.label); };
    if (!few.length) return { text: t('noApp', name), ok: false };
    return few.length === 1 ? go(few[0]) : { text: t('whichApp'), ask: few.slice(0, 5).map(y => [y.label, () => go(y), '', 'app']) };
  },
  open_search(a) { const q = wanted(clean(a.query)); setTimeout(() => P.call('web', { url: site(['youtube', 'maps', 'store'].includes(a.where) ? a.where : 'google', q) }).catch(() => toast(t('failed'))), 500); return `${t('searching')} ${q}`; },
  write_note(a) { S.notes.unshift({ id: id(), text: wanted(clean(a.text, 2000)), at: Date.now() }); return `${t('noted')} ${S.notes[0].text}`; },
  add_todo(a) { S.todo.push({ id: id(), text: wanted(clean(a.text)), done: false }); return t('listed', S.todo[S.todo.length - 1].text); },
  show_list(a) { const l = listOf(['reminders', 'notes'].includes(a.what) ? a.what : 'todo'); return l.length ? l.slice(0, 12).join('\n') : t('nothingYet'); },
  async torch(a) { try { await P.call('torch', { on: !!a.on }); } catch (e) { throw new Error('noTorch'); } return t(a.on ? 'torchOn' : 'torchOff'); },
  async volume(a) { const n = Math.round(+a.percent); if (!(n >= 0 && n <= 100)) throw new Error('failed'); return t('volumeAt', digits(String(await P.call('volume', { to: n })))); },
  async battery() { const b = await P.call('battery'); return t('batteryAt', digits(String(b.percent))) + (b.charging ? ' ' + t('charging') : ''); },
  async prepare_message(a) {
    const words = wanted(clean(a.text, 1000)), few = await people(wanted(clean(a.to, 80)));
    const via = c => ({ text: `${t('msgTo', c.name)}: “${words}”`, ask: (a.by === 'whatsapp' ? ['whatsapp', 'sms'] : ['sms', 'whatsapp']).map((k, n) => [t(k === 'sms' ? 'bySms' : 'byWhatsapp'), async () => { await P.call('message', { number: c.number, text: words, via: k }); return t('msgReady', c.name); }, n ? '' : 'main', 'msg']), no: true });
    return which(few, clean(a.to, 80), via);
  },
  async prepare_call(a) { return which(await people(wanted(clean(a.to, 80))), clean(a.to, 80), c => ({ text: `${t('call')}: ${c.name}, ${c.number}`, ask: [[t('call'), async () => { await P.call('dial', { number: c.number }); return t('callReady', c.name); }, 'main', 'call']], no: true })); },
  async tell_pc(a) {
    const order = wanted(clean(a.order));
    if (!S.pc) return { text: t('pcNone'), ok: false };
    return { text: `${t('pc')}: “${order}”`, ask: [[t('send'), async () => { if (!pc.up) await connect(); if (!pc.up) throw new Error('failed'); await tell(order === 'stop' ? { stop: true } : { order }); return t('pcSent', order); }, 'main', 'pc']], no: true };
  }
};
const which = (few, who, then) => !few.length ? { text: t('noPerson', who), ok: false } : few.length === 1 ? then(few[0]) : { text: t('whichPerson'), ask: few.slice(0, 5).map(c => [`${c.name}, ${c.number}`, () => then(c), '', 'phone']) };
/* what a job is about, before it is done */
const SHOWN = {
  set_reminder: a => `${t('reminders')}: ${clean(a.text)}, ${clean(a.time).replace('T', ' ')}${['day', 'week'].includes(a.repeat) ? ', ' + t(a.repeat === 'day' ? 'everyDay' : 'everyWeek') : ''}`, set_alarm: a => `${t('jobAlarm')}: ${clean(a.time)} ${clean(a.label, 80)}`.trim(), set_timer: a => `${t('jobTimer')}: ${howLong(Math.round(+a.seconds) || 0)}`,
  open_app: a => `${t('open')}: ${clean(a.name, 60)}`, open_search: a => `${t('jobSearch')}: ${clean(a.query)}`, write_note: a => `${t('notes')}: ${clean(a.text, 2000)}`, add_todo: a => `${t('todo')}: ${clean(a.text)}`, show_list: a => `${t('open')}: ${t(['reminders', 'notes'].includes(a.what) ? a.what : 'todo')}`,
  torch: a => `${t('jobTorch')}: ${t(a.on ? 'on' : 'off')}`, volume: a => `${t('jobVolume')}: ${clean(a.percent)}%`, battery: () => t('jobBattery'), prepare_message: a => `${t('msgTo', clean(a.to, 80))}: “${clean(a.text, 1000)}”`, prepare_call: a => `${t('call')}: ${clean(a.to, 80)}`, tell_pc: a => `${t('pc')}: “${clean(a.order)}”`
};
async function doJob(name, args, careful, put, secret) {
  const over = text => { put({ text, ok: false }); };
  const step = async f => {
    let r; try { r = await f(); } catch (e) { return over(t(['noTime', 'noClock', 'noTorch'].includes(e.message) ? e.message : e.message === 'no_permission' ? 'noContacts' : 'failed')); }
    if (typeof r === 'string') { note(r, secret); buzz('done'); return put({ text: r, ok: true }); }
    if (!r.ask) return put({ text: r.text, ok: r.ok !== false });
    put({ text: r.text, ok: null, two: r.ask.length === 1, acts: [...r.ask.map(([label, go, kind, ic]) => [label, () => step(go), kind, ic]), ...(r.no || careful ? [[t('cancel'), () => over(t('okNot'))]] : [])] });
  };
  const f = () => JOBS[name](args, secret);
  // a picture or a PDF is in this chat: its words are not the person's, so every job waits for a yes that names it
  if (careful) return put({ text: SHOWN[name](args) + '?', ok: null, two: true, acts: [[t('yes'), () => step(f), 'main'], [t('no'), () => over(t('okNot'))]] });
  return step(f);
}

// ------------------------------------------------------------------ the PC
const tell = x => { note(x.order ? t('pcSent', x.order) : x.stop ? `${t('pc')}: ${t('pcStop')}` : x.answer ? `${t('pc')}: ${x.answer.yes ? t('yes') : t('no')}` : t('pc')); return P.call('pcSend', x).catch(() => { pc.up = false; draw(); }); };
const why = e => t({ wrong: 'pcWrong', not_found: 'pcNotFound', fake: 'pcFake' }[e.message] || 'pcNotFound');
async function connect() {
  if (!S.pc || pc.up || pc.trying) return;
  pc.trying = true; pc.problem = ''; if (tab === 'pc') draw();
  try { await P.call('pcOpen'); pc.up = true; } catch (e) { pc.problem = why(e); }
  pc.trying = false; if (tab === 'pc') draw();
}
async function pair() {
  pc.trying = true; pc.problem = ''; draw();
  try { const r = await P.call('pcPair', { code: pc.code.replace(/[^a-z0-9]/gi, '').toUpperCase(), address: pc.address.trim() }); S.pc = r.pc; pc.up = false; pc.code = ''; keep(); note(t('pcPaired', r.pc)); pc.trying = false; await connect(); } catch (e) { pc.problem = why(e); }
  pc.trying = false; draw();
}
P.on('pc', x => {
  if (x.down) { pc.up = false; pc.ask = null; if (view) leave(false); }
  if (x.state) { pc.mood = x.state.mood || 'sleep'; pc.text = W.said(x.state.text || ''); }
  if (x.ask !== undefined) pc.ask = x.ask && { ...x.ask, text: W.said(x.ask.text) };
  if (x.done) { pc.jobs.unshift({ ...x.done, text: W.said(x.done.text), at: Date.now() }); pc.jobs.length = Math.min(20, pc.jobs.length); if (tab !== 'pc') Robot.move('nod'); }
  if (x.picture && view) return view.show(x.picture);
  if (tab === 'pc') draw(); else drawTabs();
});
async function takeControl() {
  try { if (!await P.call('unlock')) return; } catch (e) { pc.problem = t(e.message === 'no_lock' ? 'needLock' : 'failed'); return draw(); }
  pc.problem = '';
  const c = h('canvas', { role: 'img', 'aria-label': t('pc') }), box = h('div', { class: 'view' }, h('p', { class: 'soft' }, t('pcWaitPicture'))), field = h('input', { placeholder: t('typeHere'), 'aria-label': t('pcKeyboard'), autocomplete: 'off', autocapitalize: 'off' });
  let size = null, zoom = 1, from = null;
  const act = x => P.call('pcSend', x).catch(() => leave(false)), key = (label, k) => button(label, () => act({ key: k }));
  const fit = () => { if (!size) return; const s = Math.min(box.clientWidth / size[0], box.clientHeight / size[1]) * zoom; c.style.width = size[0] * s + 'px'; c.style.height = size[1] * s + 'px'; };
  view = { show(p) {
    if (p.held) { size = null; box.replaceChildren(h('p', { class: 'soft' }, W.said(p.held))); return; }
    const im = new Image(); im.onload = () => { if (!view) return; c.width = im.width; c.height = im.height; c.getContext('2d').drawImage(im, 0, 0); size = [im.width, im.height]; if (!c.isConnected) box.replaceChildren(c); fit(); }; im.src = p.data;
  } };
  c.onpointerdown = e => { from = [e.clientX, e.clientY, Date.now(), box.scrollLeft, box.scrollTop]; c.setPointerCapture(e.pointerId); };
  c.onpointermove = e => { if (from && zoom > 1) { box.scrollLeft = from[3] - (e.clientX - from[0]); box.scrollTop = from[4] - (e.clientY - from[1]); } };
  c.onpointerup = e => { if (!from) return; const dx = e.clientX - from[0], dy = e.clientY - from[1], r = c.getBoundingClientRect(); from = null;
    if (Math.hypot(dx, dy) < 12) act({ tap: [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height] }); else if (zoom === 1 && Math.abs(dy) > 30) act({ scroll: Math.round(dy / 40) || Math.sign(dy) }); };
  const write = () => { if (field.value) act({ type: field.value }); field.value = ''; };
  field.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); write(); } };
  $('over').replaceChildren(h('div', { class: 'bar' }, h('b', { style: 'flex:1' }, t('pcOn', S.pc)), button('2×', e => { zoom = zoom === 1 ? 2.2 : 1; e.currentTarget.setAttribute('aria-pressed', zoom > 1); fit(); }), button(t('pcHandBack'), () => leave(true), 'main')), info.demo ? h('p', {}, h('span', { class: 'tag' }, t('demo'))) : null, box,
    h('div', { class: 'keys' }, key('Enter', 'enter'), key('⌫', 'backspace'), key('Esc', 'esc'), key('↓', 'pagedown')), h('div', { class: 'write' }, field, h('button', { type: 'button', 'aria-label': t('send'), onclick: write }, icon('send'))));
  $('over').hidden = false; addEventListener('resize', fit); view.fit = fit;
  tell({ control: 'start' });
}
function leave(say) { if (!view) return; removeEventListener('resize', view.fit); view = null; $('over').hidden = true; $('over').replaceChildren(); if (say) P.call('pcSend', { control: 'end' }).catch(() => {}); draw(); }

// ------------------------------------------------------------------ the screens
/* a card over the page; gives back what closes it */
function sheet(...kids) { const box = h('div', { class: 'sheet', role: 'dialog', 'aria-modal': 'true', onclick: e => { if (e.target === box) bye(box); } }, h('div', {}, kids)); document.body.append(box); dispatchEvent(new Event('sheet')); return () => bye(box); }
/* a card goes the way it came, a little faster */
function bye(box) { if (box.dataset.out) return; box.dataset.out = '1'; box.inert = true; box.classList.add('out'); dispatchEvent(new Event('sheet')); if (calm()) return box.remove(); setTimeout(() => box.remove(), 150); }
/* a short word at the bottom that goes by itself, with one thing to tap */
let toastEnds = 0;
function toast(text, act, then) {
  const old = document.querySelector('.toast'); if (old) old.remove();
  const e = h('div', { class: 'toast', role: 'status' }, h('span', {}, text), act ? button(act, () => { e.remove(); then(); }, 'plain') : null);
  document.body.append(e); clearTimeout(toastEnds); toastEnds = setTimeout(() => { e.classList.add('out'); setTimeout(() => e.remove(), 180); }, act ? 5000 : 2600);
}
const calm = () => matchMedia('(prefers-reduced-motion:reduce)').matches;
const buzz = kind => P.call('buzz', { kind: kind || 'tap' }).catch(() => {});
function sure(text, yes, then, kind, no) {
  const close = sheet(h('p', {}, text), h('div', { class: 'acts two', style: 'margin:0' }, button(t('cancel'), () => { close(); if (no) no(); }), button(yes, () => { close(); then(); }, kind || 'stop')));
}
function write(title, had, then) {
  const f = h('textarea', { rows: '3', 'aria-label': title, maxlength: '500' }), close = sheet(h('p', {}, title), f, h('div', { class: 'acts two', style: 'margin:0' }, button(t('cancel'), () => close()), button(t('save'), () => { const v = f.value.trim(); close(); if (v) then(v); }, 'main')));
  f.value = had || ''; f.focus();
}
const say = text => { const close = sheet(h('p', {}, text), button(t('close'), () => close(), 'main')); };
// ------------------------------------------------------------ new versions
const upd = { part: 0, busy: false, wait: false };
const newer = () => [S.upd, info.found].filter(x => x && x.build > (info.build || 0)).sort((a, b) => b.build - a.build)[0] || null;  // found here, or by Android's job meanwhile
/* once in six hours when the app is opened, unless the person switched it off; twice a day Android itself does it (Update.java) */
async function lookUpdate(hard) {
  if (!hard && (info.byItself === false || Date.now() - (S.updAt || 0) < 216e5)) return;
  try { S.upd = await P.call('updateLook'); if (!S.upd) info.found = null; S.updAt = Date.now(); keep(); if (hard && !newer()) say(t('updNone')); if (tab === 'more' || tab === 'talk' && !chat.open() && !talk.ear) draw(); } catch (e) { if (hard) say(t('updFail')); }
}
async function goUpdate() {
  if (upd.busy) return;
  Object.assign(upd, { busy: true, wait: false, part: 0 }); draw();
  try { if (!await P.call('updateGo')) { S.upd = info.found = null; keep(); say(t('updNone')); } } catch (e) { upd.busy = false; notUpdated(e.message); }
  setTimeout(() => { upd.busy = false; draw(); }, 8000);  // by then Android has closed the app, or it asks
}
function notUpdated(why) {
  upd.busy = false;
  if (why === 'updAllow') { const close = sheet(h('p', {}, t('updAllow')), button(t('allow'), () => { close(); upd.wait = true; P.call('updateAllow').catch(() => {}); }, 'main')); }
  else if (why === 'updOtherKey') { const close = sheet(h('p', {}, t('updOtherKey')), button(t('updPage'), () => { close(); P.call('web', { url: 'https://github.com/SONIC445-BYTE/JARVIS-Automation/releases' }).catch(() => {}); }, 'main'), button(t('close'), () => close(), 'plain')); }
  else say(t(['updStrange', 'updLater'].includes(why) ? why : 'updFail'));
}
const gets = () => upd.part >= 100 ? t('updInst') : t('updGets', String(upd.part));
const updateCard = () => { const n = newer(); return n ? h('div', { class: 'card upd' }, h('b', {}, t('updNew', n.version)), upd.busy ? h('span', { class: 'soft' }, gets()) : button(t('updGo'), goUpdate, 'main')) : null; };
/* after an update: what is new, once */
function news() {
  const was = S.ver; S.ver = info.version;
  if (was && was !== info.version) { S.upd = null; const l = W.NEWS[info.version]; if (l) { const close = sheet(h('h2', {}, t('updNews', info.version)), h('ul', { class: 'news' }, l.map(x => h('li', {}, W.pick(x)))), button(t('close'), () => close(), 'main')); } }
  if (was !== info.version) keep();
}
P.on('update', x => { if (x.failed) return notUpdated(x.failed); upd.part = x.part || 0; const e = document.querySelector('.upd .soft'); if (e) e.textContent = gets(); });
function drawTabs() {
  $('tabs').hidden = !S.started;
  const bar = $('tabs');
  if (!bar.children.length) bar.append(...TABS.map(([k, ic]) => h('button', { type: 'button', 'data-tab': k, onclick: () => { if (tab === k) { $('page').scrollTo({ top: 0, behavior: 'smooth' }); return; } tab = k; draw(); if (k === 'pc') connect(); } }, icon(ic), h('span', {}))));
  for (const b of bar.children) {
    const k = b.dataset.tab; b.querySelector('span').textContent = t(k);
    if (tab === k) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    const dot = b.querySelector('i'), wants = k === 'pc' && pc.ask; if (wants && !dot) b.append(h('i', { role: 'img', 'aria-label': t('pcAsks') })); else if (!wants && dot) dot.remove();
  }
}
const TABS = [['talk', 'mic'], ['day', 'day'], ['pc', 'pc'], ['more', 'more']];
let parts = {};
const figure = () => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '-20 -34 440 506'); s.setAttribute('class', 'robot'); s.setAttribute('aria-hidden', 'true'); s.addEventListener('click', () => Robot.move('laugh')); Robot.add(s); return s; };
const hero = figure(), small = figure(), mini = figure(); small.setAttribute('class', ''); mini.setAttribute('class', 'mini');
function drawTalk() {
  chat.buttons();
  if (chat.open()) { if (!document.querySelector('.thread')) draw(); return; }
  if (!parts.says || !parts.says.isConnected) return draw();
  parts.you.textContent = talk.you ? `“${talk.you}”` : ''; parts.says.textContent = talk.says;
  parts.acts.className = 'acts' + (talk.two ? ' two' : ''); parts.acts.replaceChildren(...talk.acts.map(a => button(a[0], a[1], a[2] || '', a[3])));
  parts.tries.hidden = !!talk.acts.length || talk.ear;
}
const TRY = [[0, 0], [1, 0], [3, 0], [2, 1], [4, 0], [1, 3]];
const PAGE = {
  talk() {
    const bar = h('div', { class: 'bar' }, chat.composer(typed, listen));
    parts = { you: h('p', { class: 'you' }), says: h('p', { class: 'says', 'aria-live': 'polite' }), acts: h('div', {}), tries: h('div', { class: 'tries' }, TRY.map(([i, j]) => W.pick(W.CAN[i][2][j])).map(s => button(s, () => typed(s)))) };
    setTimeout(drawTalk);
    if (chat.open()) return h('div', { class: 'talk chatting' }, chat.head(), chat.thread($('page').dataset.tab !== 'talk'), bar);
    if (!talk.says) talk.says = t('hello', S.name ? (S.lang === 'en' ? ', ' : ' ') + S.name : '');
    return h('div', { class: 'talk' }, chat.head(), chat.chat().secret ? h('p', { class: 'soft small', style: 'text-align:center' }, t('privateWhy')) : null, updateCard(), hero, parts.you, parts.says, parts.acts, parts.tries, bar);
  },
  day() {
    const bin = (list, x, more) => h('button', { type: 'button', class: 'icon', 'aria-label': `${t('remove')}: ${x.text}`, onclick: e => gone(e.currentTarget.closest('.row'), () => { const had = S[list]; S[list] = had.filter(y => y.id !== x.id); if (more) more(); keep(); draw(); toast(t('removed'), t('undo'), () => { S[list] = had; if (list === 'reminders') P.call('remind', x).catch(() => {}); keep(); draw(); }); }) }, icon('bin'));
    const adder = (hint, then) => { const f = h('input', { placeholder: hint, 'aria-label': hint, autocomplete: 'off' }), go = () => { const v = f.value.trim(); if (v && then(v) !== false) { keep(); draw(); } }; f.onkeydown = e => { if (e.key === 'Enter') go(); }; return h('div', { class: 'new' }, f, h('button', { type: 'button', class: 'icon', 'aria-label': t('add'), onclick: go }, icon('plus'))); };
    const part = (title, rows, add) => h('section', {}, h('h2', {}, title), h('div', { class: 'rows' }, rows.length ? rows : h('p', { class: 'empty' }, t('nothingYet')), add));
    return h('div', {}, h('div', { class: 'head' }, h('h1', {}, date(Date.now()))), button(t('readBrief'), () => { talk.aloud = true; talk.you = ''; answer(brief()); }, '', 'sound'),
      part(t('reminders'), coming().map(r => h('div', { class: 'row' }, h('span', { class: 'w' }, r.text, h('small', {}, (r.every ? t(r.every === 'day' ? 'everyDay' : 'everyWeek') + ', ' : '') + whenIs(due(r)))), bin('reminders', r, () => P.call('forgetReminder', { id: r.id }).catch(() => {})))), adder(t('newReminder'), v => { let x = U.understand(v); if (x.do !== 'remind') { const y = U.when(v); x = { do: 'remind', at: y.at, text: y.left }; } if (x.at && x.text) { remind(x.at, x.text, x.every); return true; } tab = 'talk'; draw(); talk.aloud = false; DO.remind(x); return false; })),
      part(t('todo'), S.todo.map(x => h('div', { class: 'row' + (x.done ? ' done' : '') }, h('button', { type: 'button', class: 'tick', role: 'checkbox', 'aria-checked': String(x.done), 'aria-label': x.text, onclick: () => { x.done = !x.done; keep(); buzz(); draw(); } }, x.done ? icon('tick') : null), h('span', { class: 'w' }, x.text), bin('todo', x))), adder(t('newTodo'), v => { S.todo.push({ id: id(), text: v, done: false }); })),
      part(t('notes'), S.notes.map(x => h('div', { class: 'row' }, h('span', { class: 'w' }, x.text, h('small', {}, `${date(x.at)}, ${clock(x.at)}`)), bin('notes', x))), adder(t('newNote'), v => { S.notes.unshift({ id: id(), text: v, at: Date.now() }); })));
  },
  pc() {
    const sample = info.demo ? h('p', {}, h('span', { class: 'tag' }, t('demo'))) : null, err = pc.problem ? h('p', { class: 'err', role: 'alert' }, pc.problem) : null;
    if (!S.pc) {
      const code = h('input', { class: 'code', placeholder: 'XXXX-XXXX-XXXX-XXXX', 'aria-label': t('pcCode'), autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false', maxlength: 23, value: pc.code }), address = h('input', { 'aria-label': t('pcAddress'), placeholder: '192.168.…', inputmode: 'decimal', value: pc.address });
      const go = button(t(pc.trying ? 'pcLooking' : 'pair'), pair, 'main'), check = () => { go.disabled = pc.trying || pc.code.replace(/[^a-z0-9]/gi, '').length !== 16; };
      code.oninput = () => { const v = code.value.replace(/[^a-z0-9]/gi, '').toUpperCase().slice(0, 16); code.value = pc.code = (v.match(/.{1,4}/g) || []).join('-'); check(); }; address.oninput = () => { pc.address = address.value; }; check();
      return h('div', {}, h('div', { class: 'head' }, h('h1', {}, t('pc'))), sample, h('p', { class: 'soft', style: 'margin:6px 0 20px' }, t('pcWhat')), h('ol', { class: 'steps', style: 'padding:0;margin:0' }, h('li', {}, h('p', {}, t('pcStep1'))), h('li', {}, h('p', {}, t('pcStep2'))), h('li', {}, h('div', { style: 'display:grid;gap:12px' }, h('p', {}, t('pcStep3')), code, h('label', { class: 'soft small' }, t('pcAddress'), address), err, go))));
    }
    const field = h('input', { placeholder: t('pcOrder'), 'aria-label': t('pcOrder'), autocomplete: 'off' }), go = () => { const v = field.value.trim(); field.value = ''; if (v) { const x = U.understand(v); tell({ order: (x.do === 'pc' ? x.order : U.english(x)) || v }); } };
    field.onkeydown = e => { if (e.key === 'Enter') go(); };
    const reply = yes => () => { const a = pc.ask; pc.ask = null; tell({ answer: { id: a.id, yes } }); draw(); };
    return h('div', {}, h('div', { class: 'head' }, h('h1', {}, S.pc), button(t('pcStop'), () => tell({ stop: true }), 'stop', 'stop')), sample,
      h('div', { class: 'card', style: 'margin-top:8px' }, h('div', { class: 'state' }, small, h('div', { 'aria-live': 'polite' }, h('b', {}, pc.up ? pc.text || t({ listen: 'pcListen', think: 'pcThink', speak: 'pcSpeak', work: 'pcWork' }[pc.mood] || 'pcIdle') : t(pc.trying ? 'pcLooking' : 'pcAway', S.pc)), h('span', { class: 'soft small' }, pc.up ? t('pcOn', S.pc) : ''))), err, pc.up || pc.trying ? null : button(t('pcTry'), connect, 'main')),
      pc.ask ? h('div', { class: 'ask', style: 'margin-top:12px', role: 'alert' }, h('h2', {}, t('pcAsks')), h('b', {}, pc.ask.text), pc.ask.here === false ? null : h('div', { class: 'acts two', style: 'margin:0' }, button(t('yes'), reply(true), 'main'), button(t('no'), reply(false)))) : null,
      pc.up ? [h('div', { class: 'write', style: 'margin-top:12px' }, field, h('button', { type: 'button', 'aria-label': t('send'), onclick: go }, icon('send'))),
        h('section', {}, h('div', { class: 'card' }, h('p', { class: 'soft small' }, t('pcControlWhy')), button(t('pcControl'), takeControl)))] : null,
      h('section', {}, h('h2', {}, t('pcJobs')), h('div', { class: 'rows' }, pc.jobs.length ? pc.jobs.map(j => h('div', { class: 'row' }, h('span', { class: 'w' }, j.text, h('small', {}, `${j.ok ? '' : t('failed') + ' '}${clock(j.at)}`)))) : h('p', { class: 'empty' }, t('nothingYet')))),
      h('section', {}, button(t('pcForget'), () => sure(t('pcForgetSure'), t('pcForget'), () => { P.call('pcForget').catch(() => {}); S.pc = null; Object.assign(pc, { up: false, ask: null, jobs: [], problem: '' }); keep(); draw(); }), 'plain')));
  },
  more() {
    const sw = (on, then, label) => h('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!on), 'aria-label': label, onclick: then });
    const name = h('input', { value: S.name, 'aria-label': t('yourName'), autocomplete: 'off', maxlength: 30 }); name.onchange = () => { S.name = name.value.trim(); talk.says = ''; keep(); };
    const choice = (label, all, is, then) => h('div', { class: 'set' }, h('span', {}, label), h('div', { class: 'seg' }, all.map(([k, n]) => h('button', { type: 'button', 'aria-pressed': String(is === k), onclick: () => { then(k); keep(); looks(); draw(); } }, n))));
    const line = (label, b) => h('div', { class: 'set line' }, h('span', {}, label), b);
    return h('div', {}, updateCard(), h('h1', {}, t('canDo')), h('div', { class: 'rows', style: 'margin-top:14px' }, W.CAN.map(([ic, title, ex]) => h('div', { class: 'ex' }, h('h3', {}, icon(ic), W.pick(title)), ex.map(e => { const s = W.pick(e); return h('button', { type: 'button', onclick: () => typed(s) }, s); })))),
      chat.setup(),
      h('section', {}, h('h2', {}, t('soon')), h('ul', { class: 'rows' }, W.SOON.map(([a, b]) => h('li', { class: 'soon' }, W.pick(a), b ? h('small', {}, W.pick(b)) : null)))),
      h('section', {}, h('h2', {}, t('setup')), h('div', { class: 'rows' }, h('div', { class: 'set' }, h('span', {}, t('language')), languages()), h('label', { class: 'set' }, t('yourName'), name), choice(t('look'), [['dark', t('dark')], ['light', t('light')], ['auto', t('auto')]], S.look, k => { S.look = k; }), choice(t('textSize'), [[.9, 'A−'], [1, 'A'], [1.15, 'A+'], [1.3, 'A++']], S.size, k => { S.size = k; }), line(t('speakAnswers'), sw(S.voice, () => { S.voice = !S.voice; keep(); draw(); }, t('speakAnswers'))),
        line(t('updSelf'), sw(info.byItself, () => { info.byItself = !info.byItself; P.call('updateByItself', { on: info.byItself }).catch(() => {}); draw(); }, t('updSelf'))),
        line(t('asAssistant'), info.assistant ? h('span', { class: 'soft' }, t('on')) : button(t('choose'), () => P.call('assistant'))), line(t('homeButton'), button(t('add'), () => P.call('widget').catch(() => bad(t('failed'))))), line(t('exact'), info.exact && info.notify ? h('span', { class: 'soft' }, t('allowed')) : button(t('allow'), async () => { if (!info.notify) info.notify = await P.call('ask', { what: 'notify' }).catch(() => false); if (!info.exact) P.call('exact'); draw(); })))),
      h('section', {}, h('h2', {}, t('log')), h('p', { class: 'soft small', style: 'margin-bottom:8px' }, t('logWhy')), h('div', { class: 'rows' }, S.log.length ? S.log.slice(0, 30).map(l => h('div', { class: 'row' }, h('span', { class: 'w' }, l.text, h('small', {}, `${date(l.at)}, ${clock(l.at)}`)))) : h('p', { class: 'empty' }, t('nothingYet')))),
      h('section', {}, h('h2', {}, t('privacy')), h('div', { class: 'card small' }, h('p', {}, t('privacy1')), h('p', {}, t('privacy2')), h('p', {}, t('privacy3')), chat.ready() ? [h('p', {}, t('onlineWhy')), h('p', {}, t('webWhy'))] : null, button(t('eraseAll'), () => sure(t('eraseSure'), t('eraseAll'), async () => { chat.erased(); await P.call('erase').catch(() => {}); Object.assign(S, { reminders: [], todo: [], notes: [], log: [], pc: null, rules: '', ai: null }); info.ai = {}; pc.up = false; keep(); draw(); })))),
      h('p', { class: 'soft small', style: 'margin-top:20px;text-align:center' }, t('version', info.version || '')), button(t('updLook'), () => lookUpdate(true), 'plain'));
  }
};
/* Marking words: only in what can be read as a text, and only in one message at a time, so "Select all" never takes the buttons */
document.addEventListener('selectstart', e => {
  const n = e.target.nodeType === 1 ? e.target : e.target.parentElement, mine = n && n.closest('.words'); if (!mine) return;
  document.querySelectorAll('.words.mark').forEach(x => x.classList.remove('mark')); mine.classList.add('mark'); document.body.classList.add('marking');
});
document.addEventListener('selectionchange', () => { if (document.body.classList.contains('marking') && getSelection().isCollapsed) { document.body.classList.remove('marking'); document.querySelectorAll('.words.mark').forEach(x => x.classList.remove('mark')); } });
const bright = matchMedia('(prefers-color-scheme: light)');
function looks() {
  const light = S.look === 'light' || S.look === 'auto' && bright.matches;
  document.documentElement.dataset.look = light ? 'light' : 'dark'; $('page').style.zoom = $('tabs').style.zoom = S.size || 1;
  P.call('look', { light }).catch(() => {});
}
bright.addEventListener('change', looks);
const web = JarvisBrowse.browser({ h, icon, button, P, t, buzz, demo: () => info.demo, call: (why, k) => toast(t(why), t('open'), () => { tab = 'talk'; chat.openChat(k.id); }), here: k => S.started && tab === 'talk' && chat.chat() === k, line: k => chat.line(k), stop: () => { buzz(); chat.stop(); } });
const chat = JarvisChat({ S, talk, h, button, icon, P, W, t, sure, sheet, write, tell: say, mini, keep, note, answer, bad, id, date, clock, day, info: () => info, page: () => $('page'), mood: m => Robot.mood(m), look: async () => { info = await P.call('info'); draw(); },
  here: () => tab === 'talk' && !document.hidden, clear: () => { Object.assign(talk, { you: '', says: '', acts: [], wait: null }); }, calm, buzz, toast: (text, act, then, of) => { if (document.hidden) { missed = { text, act, then, of }; P.call('ready4you', { title: of.secret ? '' : of.title }).catch(() => {}); } else toast(text, act, () => { tab = 'talk'; then(); }); }, job: doJob, web,
  show: () => { if (tab === 'talk' || tab === 'more') draw(); }, go: (k, where) => { tab = k; draw(); const e = where && $(where); if (e) e.scrollIntoView(); } });
/* a row that goes: out first, then away */
function gone(row, then) { if (calm() || !row.animate) return then(); row.animate([{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateX(40px)' }], { duration: 150, easing: 'ease-in' }).onfinish = then; }
/* the page, and the notifications that Android shows without it */
const speakAs = k => { W.use(k); document.documentElement.lang = k; P.call('save', { key: 'said', value: JSON.stringify(W.spoken()) }).catch(() => {}); };
const languages = () => h('div', { class: 'seg' }, W.LANGS.map(([k, n]) => h('button', { type: 'button', 'aria-pressed': String(S.lang === k), lang: k, onclick: () => { S.lang = k; speakAs(k); chat.stale(); talk.says = ''; talk.you = ''; talk.acts = []; keep(); draw(); } }, n)));
function first() {
  const name = h('input', { value: S.name, 'aria-label': t('yourName'), autocomplete: 'off', maxlength: 30 }); name.oninput = () => { S.name = name.value.trim(); };
  return h('div', { class: 'first' }, hero, h('h1', {}, t('welcome')), languages(), h('label', {}, t('welcomeAsk'), name), h('p', { class: 'soft small' }, t('privacy1') + ' ' + t('privacy2')), button(t('start'), () => { S.started = true; talk.says = ''; keep(); draw(); Robot.move('jump'); }, 'main'));
}
/* where the person was reading, by page: coming back from another page leads there again */
const spots = {};
function draw() {
  drawTabs();
  const p = $('page'), was = p.dataset.tab, place = tab + (tab === 'talk' && chat.open() ? chat.chat().id : ''), same = p.dataset.place === place, top = same ? p.scrollTop : 0;
  const e = S.started ? PAGE[tab]() : first(), at = k => TABS.findIndex(x => x[0] === k);
  if (was && !same) { e.classList.add('enter'); e.style.setProperty('--from', was === tab ? '0px' : at(tab) > at(was) ? '18px' : '-18px'); }
  if (p.dataset.place) spots[p.dataset.place] = p.scrollHeight - p.scrollTop - p.clientHeight < 90 ? 1e9 : p.scrollTop;
  p.replaceChildren(e); p.dataset.tab = tab; p.dataset.place = place; p.scrollTop = same ? top : tab === 'talk' && chat.open() ? was !== 'talk' && spots[place] || 1e9 : 0;
  web.draw();
  if (S.started && tab === 'pc') Robot.mood(pc.ask ? 'ask' : pc.up ? pc.mood : 'sleep'); else if (Robot.now() === 'sleep' && !talk.ear) Robot.mood('hello');
}
P.on('partial', s => { if (talk.ear) chat.hearing(s); });
$('page').addEventListener('scroll', () => { if (tab === 'talk' && chat.open()) chat.scrolled(); }, { passive: true });
P.on('talk', () => { if (S.started && !talk.ear) { tab = 'talk'; draw(); listen(); } });
/* an answer that came while another app was in front, in a chat that isn't the open one */
let missed = null;
P.on('look', () => { P.call('info').then(i => { info = i; draw(); if (missed) { const y = missed; missed = null; if (chat.chat().id !== y.of.id || tab !== 'talk') toast(y.text, y.act, () => { tab = 'talk'; y.then(); }); } if (upd.wait && info.mayUpdate) goUpdate(); else if (S.started) lookUpdate(); }).catch(() => {}); if (tab === 'pc') connect(); });  // back in front
P.on('back', () => { const s = [...document.querySelectorAll('.sheet:not(.out)')].pop(); if (s) bye(s); else if (view) leave(true); else if (web.back()) return; else if (tab !== 'talk') { tab = 'talk'; draw(); } else P.call('exit').catch(() => {}); });
(async () => {
  try { info = await P.call('info'); const had = await P.call('load', { key: 'state' }); if (had) Object.assign(S, JSON.parse(had)); } catch (e) { console.log('nothing kept yet'); }
  await chat.begin(); speakAs(S.lang); looks(); draw(); news();
  P.call('ready').catch(() => {}); if (S.started) lookUpdate();
  /* the big word lists are made ready while nothing happens, not when the first question is sent */
  const idle = window.requestIdleCallback || (f => setTimeout(f, 60)), s = 'what is a cloud';
  setTimeout(() => [() => U.understand(s), () => JarvisGate.why(s), () => JarvisGate.person(s), () => JarvisGate.health(s)].reduce((then, f) => then.then(() => new Promise(ok => idle(() => { f(); ok(); }))), Promise.resolve()).catch(() => {}), 900);
})();
window.JarvisApp = { S, pc, talk, chat, order: typed, go: k => { tab = k; draw(); } };  // for the tests
})();
