/* What does the person want? English, Hindi and Bengali, written in their own letters or in
 * English ones ("kal subah 8 baje dawa ki yaad dilana"). Rules only: no AI, no network, so
 * nothing that is said leaves the phone here. Works in the page and in node (phone/test). */
(function (root) {
'use strict';
const N = s => s.normalize('NFC');
const rx = (s, f) => new RegExp(N(s), f || 'u');
/* a whole word also in Hindi and Bengali letters, where \b doesn't work */
const w = s => `(?<=^|\\s)(?:${s})(?=\\s|$)`;

// ------------------------------------------------------------------ numbers
const NUM = {};
const num = (n, s) => N(s).split(' ').forEach(x => { NUM[x] = n; });
num(0, 'zero shunya शून्य shunno শূন্য'); num(1, 'one ek एक এক'); num(2, 'two do दो dui দুই du দু duto দুটো'); num(3, 'three teen तीन tin তিন');
num(4, 'four char chaar चार চার'); num(5, 'five paanch panch पांच पाँच পাঁচ pach'); num(6, 'six chhe chhah chah छह छः छे choy chhoy ছয় ছ');
num(7, 'seven saat सात sat shat সাত'); num(8, 'eight aath आठ aat আট'); num(9, 'nine nau नौ noy নয় ন'); num(10, 'ten das दस dosh দশ');
num(11, 'eleven gyarah gyaarah ग्यारह egaro এগারো এগার'); num(12, 'twelve barah baarah बारह baro বারো বার'); num(13, 'thirteen'); num(14, 'fourteen');
num(15, 'fifteen pandrah पंद्रह पन्द्रह ponero পনেরো পনের'); num(16, 'sixteen'); num(17, 'seventeen'); num(18, 'eighteen'); num(19, 'nineteen');
num(20, 'twenty bees बीस bish kuri বিশ কুড়ি'); num(25, 'pachees पच्चीस pochish পঁচিশ'); num(30, 'thirty tees तीस tirish trish ত্রিশ তিরিশ'); num(40, 'forty chalis चालीस chollish চল্লিশ');
num(45, 'paintalis पैंतालीस poytallish পঁয়তাল্লিশ'); num(50, 'fifty pachas पचास ponchash পঞ্চাশ'); num(60, 'sixty saath साठ shat_ ষাট'); num(70, 'seventy'); num(80, 'eighty');
num(90, 'ninety'); num(100, 'hundred sau सौ ekso একশো');
/* these are also other words ("ek alarm", "do" = give, "char", "bar") and count only in front of a time or a unit */
const SHY = new Set(N('ek एक এক do दो du দু char dui das sat shat baro বার noy tin tees saath').split(' '));
const UNIT_AFTER = rx('^\\s*(?:baje|baj|बजे|बज|ta|tay|tar|te|টা|টায়|টার|টে|টোয়|টোর|:|minute|minutes|min|minit|मिनट|মিনিট|hour|hours|ghant\\S*|घंट\\S*|घण्ट\\S*|ghont\\S*|ঘণ্ট\\S*|ঘন্ট\\S*|second\\S*|सेकंड|সেকেন্ড|din|दिन|দিন|day|days|week|weeks|percent|प्रतिशत|শতাংশ|o\'clock|am|pm|guna|gun|गुणा|গুণ)');
function digits(t) {
  t = t.replace(/[०-९]/g, d => d.charCodeAt(0) - 0x966).replace(/[০-৯]/g, d => d.charCodeAt(0) - 0x9E6);
  // "পাঁচটায়": the number sticks to its ending
  t = t.replace(rx('(\\S+?)(টোয়|টোর|টায়|টার|টা|টে)(?=\\s|$)', 'gu'), (all, a, b) => a === N('এক') && b === N('টা') ? all : a in NUM ? `${NUM[a]} ${b}` : /^\d+$/.test(a) ? `${a} ${b}` : all);
  t = t.replace(/(?<=^|\s)(\d{1,2})(tay|tar|ta|te|baje)(?=\s|$)/g, '$1 $2');
  const out = t.split(' ');
  for (let i = 0; i < out.length; i++) {
    const n = NUM[out[i]];
    if (n === undefined) continue;
    const next = out.slice(i + 1).join(' ');
    if (SHY.has(out[i]) && !UNIT_AFTER.test(next)) continue;
    const small = NUM[out[i + 1]];
    if (n >= 20 && n % 10 === 0 && n < 100 && small > 0 && small < 10 && !SHY.has(out[i + 1])) { out[i] = String(n + small); out.splice(i + 1, 1); } else out[i] = String(n);
  }
  return out.join(' ').replace(/(\d+) 100(?=\s|$)/g, (_, a) => String(a * 100)).replace(/(\d+) and (?:a )?half(?=\s)/g, '$1.5')
    .replace(rx('(?:saadhe|sadhe|saadhey|साढ़े|sare|share|সাড়ে)\\s+(\\d+)(?=\\s*(?:min|मिनट|মিনিট|hour|ghant|घंट|घण्ट|ghont|ঘণ্ট|ঘন্ট))', 'gu'), '$1.5');
}

function clean(text) {
  let t = N(String(text || '')).toLowerCase().replace(/[“”"’‘`]/g, m => m === '’' || m === '‘' ? "'" : ' ').replace(/[?!।;…]/g, ' ').replace(/,(?!\d)/g, ' ').replace(/(\d),(?=\d{3})/g, '$1').replace(/\.(?=\s|$)/g, ' ');
  t = t.replace(/\s+/g, ' ').trim();
  t = t.replace(rx('^(?:(?:hey|hi|ok|okay|hello|yo|are|arre|अरे|ऐ|হে|এই|ওহে) )?(?:jarvis|jervis|जार्विस|जारविस|जर्विस|জার্ভিস|জারভিস|জার্বিস)(?=\\s|$)'), '').trim();
  t = t.replace(rx('(?<=^|\\s)phone pe(?= (?:kholo|khol|khulo|chalu|open))'), 'phonepe');
  t = t.replace(rx('^(?:(?:please|plz|can you|could you|will you|would you|kindly|just|zara|jara|ज़रा|जरा|कृपया|প্লিজ|দয়া করে|একটু|ektu) )+'), '').replace(rx('(?: (?:please|plz|प्लीज|प्लीज़|প্লিজ|for me))+$'), '');
  return digits(t.trim());
}

// ------------------------------------------------------------------ time
const WEEK = [
  'sunday|ravivar|raviwar|itwar|रविवार|इतवार|robibar|rabibar|রবিবার', 'monday|somvar|somwar|सोमवार|sombar|shombar|সোমবার', 'tuesday|mangalvar|mangalwar|मंगलवार|mongolbar|মঙ্গলবার',
  'wednesday|budhvar|budhwar|बुधवार|budhbar|বুধবার', 'thursday|guruvar|guruwar|brihaspativar|गुरुवार|बृहस्पतिवार|brihospotibar|বৃহস্পতিবার', 'friday|shukravar|shukrawar|शुक्रवार|shukrobar|sukrobar|শুক্রবার',
  'saturday|shanivar|shaniwar|शनिवार|shonibar|sonibar|শনিবার'];
const MONTH = ['jan(?:uary)?|जनवरी|জানুয়ারি', 'feb(?:ruary)?|फरवरी|ফেব্রুয়ারি', 'mar(?:ch)?|मार्च|মার্চ', 'apr(?:il)?|अप्रैल|এপ্রিল', 'may|मई|মে', 'jun(?:e)?|जून|জুন', 'jul(?:y)?|जुलाई|জুলাই', 'aug(?:ust)?|अगस्त|আগস্ট',
  'sep(?:t(?:ember)?)?|सितंबर|सितम्बर|সেপ্টেম্বর', 'oct(?:ober)?|अक्टूबर|অক্টোবর', 'nov(?:ember)?|नवंबर|नवम्बर|নভেম্বর', 'dec(?:ember)?|दिसंबर|दिसम्बर|ডিসেম্বর'];
const PART = [
  [8, 0, 'in the morning|this morning|morning|subah|subeh|सुबह|सवेरे|savere|sokal|sokale|shokal|shokale|সকাল|সকালে|bhor|bhore|ভোর|ভোরে'],
  [12, 1, 'at noon|noon|dopahar|dopeher|दोपहर|dupur|dupure|দুপুর|দুপুরে'],
  [16, 1, 'in the afternoon|this afternoon|afternoon|bikel|bikele|bikal|বিকেল|বিকেলে|বিকাল|বিকালে'],
  [18, 1, 'in the evening|this evening|evening|shaam|sham|शाम|sondhya|sondhe|sondhebela|shondha|সন্ধ্যা|সন্ধ্যায়|সন্ধে|সন্ধেবেলা|সন্ধ্যাবেলা'],
  [21, 2, 'at night|tonight|this night|night|raat|rat|rate|raate|रात|রাত|রাতে']];
const HOUR = 36e5, MIN = 6e4;

/* Finds the time in `t`; gives back when, and the sentence without it. */
function when(t, now, order) {
  let day = null, clock = null, part = null, left = t, m;
  const take = re => { const x = left.match(re); if (x) left = (left.slice(0, x.index) + ' ' + left.slice(x.index + x[0].length)).replace(/\s+/g, ' ').trim(); return x; };
  const amount = s => rx('^(?:half an|half|aadh\\S*|adh\\S*|आधे|आधा|आधी|আধ\\S*)$').test(s) ? .5 : rx('^(?:dedh|डेढ़|der|দেড়)$').test(s) ? 1.5 : rx('^(?:dhai|dhaai|ढाई|arai|আড়াই)$').test(s) ? 2.5 : rx('^(?:an?|ek|एक|এক)$').test(s) ? 1 : +s;
  const HOW = "\\d+(?:\\.\\d+)?|half an|half|an?|ek|एक|এক|aadhe|aadha|adha|adh|aadh|आधे|आधा|আধা|আধ|dedh|डेढ़|der|দেড়|dhai|dhaai|ढाई|arai|আড়াই";
  const UNITS = [[1e3, 'seconds?|secs?|सेकंड|সেকেন্ড'], [MIN, 'minutes?|mins?|minit|मिनट|মিনিট'], [HOUR, "hours?|hrs?|ghant\\S*|घंट\\S*|घण्ट\\S*|ghont\\S*|ঘণ্ট\\S*|ঘন্ট\\S*"], [24 * HOUR, 'days?|din|दिन|দিন'], [168 * HOUR, 'weeks?|hafte|हफ्ते|सप्ताह|soptaho|সপ্তাহ']];
  for (const [ms, u] of UNITS) {
    if ((m = take(rx(`(?:${w('in|after')}\\s+)(${HOW})\\s+(?:${u})(?=\\s|$)`))) || (m = take(rx(`(?<=^|\\s)(${HOW})\\s*(?:${u})\\s+(?:from now|later|baad|ke baad|mein|me|bad|बाद|के बाद|में|pore|por|পরে|পর|পরেই)(?=\\s|$)`)))) {
      if (ms < 24 * HOUR) return { at: now.getTime() + amount(m[1]) * ms, left, exact: true };
      day = Math.round(amount(m[1]) * ms / (24 * HOUR)); break;
    }
  }
  if (take(rx(w('day after tomorrow|parson|parso|परसों|porshu|poroshu|পরশু')))) day = 2;
  else if (take(rx(w('tomorrow|tmrw|tomorow|kal|कल|agamikal|agamikaal|agami kal|kalke|আগামীকাল|আগামী কাল|কালকে|কাল')))) day = 1;
  else if ((m = left.match(rx(w('tonight')))) || take(rx(w('today|aaj|आज|aj|aajke|ajke|আজ|আজকে')))) day = 0;
  if (day === null) WEEK.some((x, i) => { if (!take(rx(w(`(?:on |next |this |coming |is |अगले |agle |ei |agami |আগামী )?(?:${x})(?: ko| को)?`)))) return false; day = (i - now.getDay() + 7) % 7 || 7; return true; });
  let date = null;
  if (day === null) MONTH.some((x, i) => {
    const a = take(rx(w(`(?:on )?(?:the )?(\\d{1,2})(?:st|nd|rd|th)? (?:of )?(?:${x})(?: ko| को| তারিখে?)?`))) || take(rx(w(`(?:on )?(?:${x}) (\\d{1,2})(?:st|nd|rd|th)?`)));
    if (!a || +a[1] < 1 || +a[1] > 31) return false;
    date = new Date(now.getFullYear(), i, +a[1]); if (date.getMonth() !== i) { date = null; return false; }
    if (date.getTime() + 24 * HOUR <= now.getTime()) date.setFullYear(date.getFullYear() + 1);
    return true;
  });
  const half = "(half past|quarter past|quarter to|saadhe|sadhe|saadhey|साढ़े|sare|share|সাড়ে|sava|sawa|सवा|sowa|soya|সোয়া|paune|पौने|poune|পৌনে)";
  const BAJE = "(?:o'clock|oclock|baje|baj|बजे|बज|tay|ta|tar|te|toy|to|টায়|টা|টার|টে|টোয়|টোর)";
  const shift = s => rx('^(?:half past|sa+dhe\\S*|साढ़े|sha?re|সাড়ে)$').test(s) ? 30 : rx('^(?:quarter past|sa[vw]a|सवा|so[wy]a|সোয়া)$').test(s) ? 15 : -15;
  if ((m = take(rx(`(?:${w('at|by|for')}\\s+)?(?<=^|\\s)${half}\\s+(\\d{1,2})(?:\\s*(am|pm))?(?:\\s*${BAJE})?(?:\\s*(?:ko|को|e))?(?=\\s|$)`)))) clock = [+m[2], shift(m[1]), m[3]];
  else if ((m = take(rx(`(?<=^|\\s)(?:dedh|डेढ़|der|দেড়)\\s*${BAJE}(?=\\s|$)`)))) clock = [1, 30];
  else if ((m = take(rx(`(?<=^|\\s)(?:dhai|dhaai|ढाई|arai|আড়াই)\\s*${BAJE}(?=\\s|$)`)))) clock = [2, 30];
  else if ((m = take(rx(`(?:${w('at|by|for')}\\s+)?(?<=^|\\s)(\\d{1,2})[:.](\\d{2})\\s*(am|pm|a\\.m|p\\.m)?(?:\\s*${BAJE})?(?:\\s*(?:ko|को))?(?=\\s|$)`))) && +m[1] < 25 && +m[2] < 60) clock = [+m[1], +m[2], m[3]];
  else if ((m = take(rx("(?:(?<=^|\\s)(?:at|by|for)\\s+)?(?<=^|\\s)(\\d{1,2})\\s*(am|pm|a\\.m|p\\.m)(?=\\s|$)")))) clock = [+m[1], 0, m[2]];
  else if ((m = take(rx(`(?:${w('at|by|for')}\\s+)?(?<=^|\\s)(\\d{1,2})\\s*${BAJE}(?:\\s*(?:ko|को))?(?=\\s|$)`)))) clock = [+m[1], 0];
  else if (take(rx(w('at midnight|midnight|aadhi raat|आधी रात|majhraat|মাঝরাত|মাঝরাতে')))) { clock = [0, 0, '24']; day = day === null || day === 0 ? 1 : day + 1; }
  else if (order !== 'loose' && (m = take(rx("(?<=^|\\s)(?:at|by|for)\\s+(\\d{1,2})(?=\\s|$)"))) && +m[1] < 25) clock = [+m[1], 0];
  for (const p of PART) if (take(rx(w(`(?:${p[2]})(?: ko| ke| को| के| mein| में)?`)))) { part = p; break; }
  if (day === null && date === null && !clock && !part) return { at: null, left: t };
  if (!clock && rx(`(?<=^|\\s)${half}(?=\\s|$)|(?<=^|\\s)${BAJE.replace('ta|', '').replace('te|', '').replace('to|', '')}(?=\\s|$)`).test(left)) return { at: null, left };  // a time was said but not understood: ask
  const at = date ? new Date(date) : new Date(now.getFullYear(), now.getMonth(), now.getDate() + (day || 0));
  let h, mi;
  if (!clock) { h = part ? part[0] : 9; mi = 0; } else {
    h = clock[0]; mi = clock[1];
    const half2 = clock[2] ? clock[2][0] : '';
    if (h > 24 || (half2 && half2 !== '2' && (h > 12 || h < 1))) return { at: null, left: t };
    if (half2 === 'p') h = h % 12 + 12; else if (half2 === 'a') h = h % 12;
    else if (half2 !== '2' && h <= 12) {
      if (part) h = part[1] === 0 ? h % 12 : part[1] === 1 ? (h >= 11 && part[0] === 12 ? h : h % 12 + 12) : h === 12 ? 24 : h <= 4 ? h + 24 : h + 12;  // "raat 2 baje" is after midnight
      else if (day || date) h = h >= 7 && h < 12 ? h : h % 12 + 12;
      else { const hit = [h % 12, h % 12 + 12, h % 12 + 24].find(x => at.getTime() + x * HOUR + mi * MIN > now.getTime()); h = hit === undefined ? h % 12 + 24 : hit; }
    }
  }
  at.setHours(h, mi, 0, 0);
  if (at.getTime() <= now.getTime() && !date) { if (day === null || day === 0) at.setDate(at.getDate() + 1); }
  return { at: at.getTime(), left, exact: !!clock, open: !!clock && !clock[2] && !part && clock[0] <= 12 };
}

/* "1 hour 20 minutes" in seconds, for a timer */
function duration(t) {
  let s = 0, m;
  const one = (u, k) => { if ((m = t.match(rx(`(\\d+(?:\\.\\d+)?|half an|half|an?|ek|एक|এক|aadhe|aadha|adh|आधे|আধ|dedh|डेढ़|der|দেড়)\\s*(?:-)?\\s*(?:${u})`)))) s += k * (/^\d/.test(m[1]) ? +m[1] : rx('^(?:half|a+dh|आधे|আধ|adh)').test(m[1]) ? .5 : rx('^(?:dedh|डेढ़|der|দেড়)$').test(m[1]) ? 1.5 : 1); };
  one('hours?|hrs?|ghant|घंट|घण्ट|ghont|ঘণ্ট|ঘন্ট', 3600); one('minutes?|mins?|minit|मिनट|মিনিট', 60); one('seconds?|secs?|सेकंड|সেকেন্ড', 1);
  return Math.round(s);
}

// ------------------------------------------------------------------ sums and units
function sum(t) {
  t = t.replace(rx('^(?:what(?:\'s| is)|how much is|calculate|work out|kitna hota hai|कितना होता है|bolo)\\s+'), '').replace(rx('\\s*(?:kitna hota hai|kitna hai|कितना होता है|कितना है|कितने होते हैं|koto hoy|koto|কত হয়|কত|=)$'), '').trim();
  let m; m = t.match(rx('^(\\d+(?:\\.\\d+)?)\\s*(?:%|percent|per cent|प्रतिशत|শতাংশ)\\s*(?:of)\\s*(\\d+(?:\\.\\d+)?)$')) || (m = t.match(rx('^(\\d+(?:\\.\\d+)?)\\s*(?:ka|का|er|এর)\\s*(\\d+(?:\\.\\d+)?)\\s*(?:%|percent|प्रतिशत|শতাংশ)$'))) && [0, m[2], m[1]];
  if (m) return +m[1] * +m[2] / 100;
  if ((m = t.match(/^half of (\d+(?:\.\d+)?)$/))) return +m[1] / 2;
  if ((m = t.match(/^(?:the )?square root of (\d+(?:\.\d+)?)$/))) return Math.sqrt(+m[1]);
  t = t.replace(rx(w('plus|jod|jama|जोड़|जमा|jog|যোগ'), 'gu'), '+').replace(rx(w('minus|ghata|ghatao|घटा|biyog|বিয়োগ'), 'gu'), '-').replace(rx(w('times|multiplied by|into|x|guna|gun|गुणा|गुना|গুণ'), 'gu'), '*').replace(rx(w('divided by|over|bhag|bhaag|भाग|ভাগ'), 'gu'), '/').replace(/[×✕]/g, '*').replace(/÷/g, '/').replace(/−/g, '-').replace(/ squared/g, '^2').replace(/\s+/g, '');
  if (!/^[-+*/().^\d]+$/.test(t) || !/\d[-+*/^]/.test(t) || t.length > 80) return null;
  let i = 0;  // a small reader of its own: never eval() on what was heard
  const factor = () => { if (t[i] === '-') { i++; return -factor(); } let v; if (t[i] === '(') { i++; v = add(); if (t[i++] !== ')') throw 0; } else { const x = /^\d+(?:\.\d+)?/.exec(t.slice(i)); if (!x) throw 0; i += x[0].length; v = +x[0]; } if (t[i] === '^') { i++; v = Math.pow(v, factor()); } return v; };
  const mul = () => { let v = factor(); while (t[i] === '*' || t[i] === '/') v = t[i++] === '*' ? v * factor() : v / factor(); return v; };
  const add = () => { let v = mul(); while (t[i] === '+' || t[i] === '-') v = t[i++] === '+' ? v + mul() : v - mul(); return v; };
  try { const v = add(); return i === t.length ? v : null; } catch (e) { return null; }
}
const UNIT = [  // name, how it is said, kind, how many of the base unit
  ['mm', 'mm|millimet(?:er|re)s?', 'l', .001], ['cm', 'cm|centimet(?:er|re)s?|सेंटीमीटर|সেন্টিমিটার', 'l', .01], ['m', 'm|met(?:er|re)s?|मीटर|মিটার', 'l', 1], ['km', 'km|kms|kilomet(?:er|re)s?|किलोमीटर|কিলোমিটার', 'l', 1000],
  ['in', 'inch(?:es)?|इंच|ইঞ্চি', 'l', .0254], ['ft', 'ft|feet|foot|फुट|फीट|ফুট', 'l', .3048], ['yd', 'yards?|गज|গজ', 'l', .9144], ['mi', 'miles?|मील|মাইল', 'l', 1609.344],
  ['mg', 'mg|milligrams?|मिलीग्राम|মিলিগ্রাম', 'm', 1e-6], ['g', 'g|grams?|gm|ग्राम|গ্রাম', 'm', .001], ['kg', 'kg|kgs|kilos?|kilograms?|किलो|किलोग्राम|কেজি|কিলো', 'm', 1], ['lb', 'lbs?|pounds?|पाउंड|পাউন্ড', 'm', .45359237], ['oz', 'oz|ounces?', 'm', .028349523],
  ['ml', 'ml|millilit(?:er|re)s?|मिलीलीटर|মিলিলিটার', 'v', .001], ['L', 'l|lit(?:er|re)s?|लीटर|লিটার', 'v', 1], ['tsp', 'teaspoons?|tsp', 'v', .00492892], ['tbsp', 'tablespoons?|tbsp', 'v', .0147868], ['cups', 'cups?|कप|কাপ', 'v', .236588],
  ['°C', '(?:degrees? )?(?:c|celsius|centigrade)|सेल्सियस|সেলসিয়াস', 't', 0], ['°F', '(?:degrees? )?(?:f|fahrenheit)|फारेनहाइट|ফারেনহাইট', 't', 1]];
function units(t) {
  t = t.replace(rx("^(?:what(?:'s| is)|convert|how much is|change)\\s+"), '').replace(rx('\\s*(?:kitna hota hai|kitna hai|कितना होता है|कितना है|koto|কত|hota hai)$'), '');
  let m = t.match(rx('^(-?\\d+(?:\\.\\d+)?)\\s*(\\S+?)(?:\\s+(?:mein|me|में|e|এ)|ে)\\s+(?:kitne|kitna|कितने|कितना|koto|কত)\\s+(\\S+)(?:\\s+(?:hote hain|hota hai|होते हैं|होता है|hoy|হয়))?$'));
  if (!m) m = t.match(rx('^(-?\\d+(?:\\.\\d+)?)\\s*(.+?)\\s+(?:in|to|into|mein|me|में|e|এ|ko|को)\\s+(.+?)(?:\\s+(?:mein|में|e|এ|badlo|बदलो))?$'));
  if (!m) { const h = t.match(/^how many (.+?) (?:is|are|in|are in|are there in) (?:an? )?(\d+(?:\.\d+)?)? ?(.+)$/); if (h) m = [0, h[2] || '1', h[3], h[1]]; }
  if (!m) return null;
  const f = s => UNIT.find(u => rx(`^(?:${u[1]})$`).test(s.trim())), a = f(m[2]), b = f(m[3]);
  if (!a || !b || a[2] !== b[2]) return null;
  const v = +m[1], out = a[2] === 't' ? (a[3] === b[3] ? v : a[3] ? (v - 32) * 5 / 9 : v * 9 / 5 + 32) : v * a[3] / b[3];
  return { from: `${m[1]} ${a[0]}`, value: out, unit: b[0] };
}
const show = v => { if (!isFinite(v)) return null; const r = Math.abs(v) >= 1e15 ? v.toExponential(6) : String(+v.toPrecision(12)); return r.includes('e') || !r.includes('.') ? r : String(+v.toFixed(Math.abs(v) < 1 ? 6 : 4)); };

// ------------------------------------------------------------------ what is wanted
const FILL = new Set(N("to that about for me a an the at on by of and set reminder mujhe mujhko मुझे मुझको ki कि की ke के liye लिए ko को ka का se par lagao laga लगाओ लगा do दो dena देना de दे karo करो kar कर ek एक hai है amake amay আমাকে আমায় je যে jonno জন্য jonne er এর ta টা te তে dao দাও dio দিও দিয়ো diyo koro করো kore করে ekta একটা একটি e").split(' '));
function trim(s) { const a = s.split(' ').filter(Boolean); while (a.length && FILL.has(a[0])) a.shift(); while (a.length && FILL.has(a[a.length - 1])) a.pop(); return a.join(' '); }

const RE = {};
const def = (k, s) => { RE[k] = rx(s); };
def('stop', "^(?:stop|stop it|be quiet|quiet|shut up|enough|cancel|ruko|ruk jao|bas|chup|रुको|रुक जाओ|बस|चुप|thamo|tham|chup koro|থামো|থাম|চুপ|চুপ করো|বন্ধ করো)$");
const PC = "(?:pc|p c|computer|laptop|desktop|पीसी|कंप्यूटर|कम्प्यूटर|लैपटॉप|পিসি|কম্পিউটার|ল্যাপটপ)";
def('pc1', `^(?:(?:on|in) (?:my |the )?${PC}|(?:tell|ask) (?:my |the )?(?:${PC}|jarvis on (?:my |the )?pc)(?: to)?|(?:mere |मेरे )?${PC} (?:par|pe|pr|mein|me|पर|में|पे)|(?:amar |আমার )?${PC}\\s?(?:te|e|তে|এ|ে))\\s+(.+)$`);
def('pc2', `^(.+?)\\s+(?:on|in) (?:my |the )?${PC}$`);
def('every', w('every ?day|daily|each day|har roz|harroz|har din|roz|rozana|हर रोज़|हर रोज|रोज़|रोज|हर दिन|प्रतिदिन|protidin|roj|প্রতিদিন|রোজ'));
def('weekly', w('every|each|har|हर|proti|প্রতি'));
def('cancel', "cancel|delete|remove|turn off|switch off|hata\\S*|हटा\\S*|band kar\\S*|बंद कर\\S*|bondho|বন্ধ|batil|বাতিল|muche|মুছে|radd|रद्द");
def('remind', "remind me|reminder|(?:don't|dont|do not) let me forget|yaad (?:dila|kara|karwa)\\S*|याद (?:दिला|करा|करवा)\\S*|रिमाइंडर|mone (?:kori|korie|koriye|kora)\\S*(?: d\\S+)?|মনে (?:করি|করা)\\S*(?: দ\\S+)?|রিমাইন্ডার");
def('alarm', "alarm|अलार्म|अलारम|অ্যালার্ম|এলার্ম|অ্যালারম|আলার্ম|wake me|(?:need|have|want) to (?:get|wake) up|get me up|jaga(?: d\\S+|na|o|dena)?(?=\\s|$)|जगा\\S*|utha (?:dena|do)|उठा (?:देना|दो)|jagiye|জাগিয়ে|জাগিও|deke d\\S+|ডেকে দ\\S+|tule d\\S+|তুলে দ\\S+");
def('timer', 'timer|टाइमर|টাইমার|countdown');
def('call1', "^(?:call|phone|ring up|ring|dial|make a call to)\\s+(.+)$"); def('call0', "^give\\s+(.+?)\\s+a (?:call|ring)$");
def('call2', "^(.+?)\\s*(?:ko|को|ke|কে)\\s+(?:(?:ek|एक|ekta|একটা|1 टा)\\s+)?(?:phone|call|phon|फोन|फ़ोन|कॉल|ফোন|কল)(?:\\s+\\S+){0,2}$");
def('msg1', "^(?:send (?:a |an )?(?:whatsapp |text |sms )?(?:message |msg |text )?(?:on whatsapp )?to|send|whatsapp|message|text|sms|msg)\\s+(.+?)\\s+(?:that|saying|and say|to say|say|:)\\s+(.+)$");
def('msg2', "^(?:send (?:a |an )?(?:whatsapp |text |sms )?(?:message |msg |text )?(?:on whatsapp )?to|whatsapp|message|text|sms|msg)\\s+(.+)$");
def('msg3', "^(.+?)\\s*(?:ko|को|ke|কে)\\s+(?:(?:whatsapp|व्हाट्सएप|व्हाट्सऐप|হোয়াটসঅ্যাপ)\\s*(?:par|pe|पर|e|এ|ে|te|তে)?\\s*)?(?:(?:ek|एक|ekta|একটা)\\s+)?(?:message|msg|sms|whatsapp|मैसेज|मेसेज|संदेश|মেসেজ|ম্যাসেজ|বার্তা)(?:\\s+(?:karo|kar do|bhejo|bhej do|करो|कर दो|भेजो|भेज दो|koro|kore dao|pathao|pathiye dao|dao|করো|করে দাও|পাঠাও|পাঠিয়ে দাও|দাও))?(?:\\s+(?:ki|कि|je|যে|bolo)?\\s*(.+))?$");
def('tell', "^(.+?)\\s*(?:ko|को|ke|কে)\\s+(?:bolo|bol do|bolna|keh do|kaho|bata do|बोलो|बोल दो|कह दो|कहो|बता दो|bole dao|bolo je|বলো|বলে দাও|জানিয়ে দাও)\\s+(?:(?:ki|कि|je|যে)\\s+)?(.+)$");
def('todo0', "^(.+?) add to (?:my |the )?list$|^(?:(?:meri|mere|मेरी|मेरे|amar|আমার)\\s+)?(?:list|लिस्ट|सूची|লিস্ট|তালিকা)\\s*(?:mein|me|main|में|e|te|এ|ে|তে|য়)\\s+(.+?)\\s+(?:daalo|dalo|daal do|dal do|jodo|add karo|likho|likh do|डालो|डाल दो|जोड़ो|लिखो|लिख दो|jog koro|rakho|lekho|add koro|যোগ করো|রাখো|লেখো|অ্যাড করো|লিখে রাখো)$");
def('todo1', "^(?:add|put|write)\\s+(.+?)\\s+(?:to|on|in|into)\\s+(?:my |the )?(?:to ?-?do(?: list)?|shopping list|grocery list|list)$");
def('todo2', "^(.+?)\\s+(?:ko\\s+|को\\s+|ta\\s+)?(?:(?:meri|मेरी|amar|আমার)\\s+)?(?:to ?do )?(?:list|लिस्ट|सूची|লিস্ট|তালিকা)\\s*(?:mein|me|main|में|e|te|এ|ে|তে|য়)\\s+(?:daalo|dalo|daal do|dal do|jodo|add karo|add kar do|likho|likh do|डालो|डाल दो|जोड़ो|जोड़ दो|लिखो|लिख दो|ऐड करो|jog koro|rakho|lekho|likho|add koro|যোগ করো|রাখো|লেখো|অ্যাড করো|লিখে রাখো)$");
def('note1', "^(?:take a note|make a note|note down|jot down|note karo|note kar lo|note koro|note|write down|remember|likho|likh lo|नोट करो|नोट कर लो|लिखो|लिख लो|নোট করো|লেখো|লিখে রাখো)(?:\\s+(?:that|of|ki|कि|je|যে|:))?\\s+(.+)$");
def('note2', "^(.+?)\\s+(?:note karo|note kar lo|note kar do|likh lo|likh do|नोट करो|नोट कर लो|लिख लो|note koro|note kore rakho|likhe rakho|likhe nao|নোট করো|নোট করে রাখো|লিখে রাখো|লিখে নাও)$");
def('ask', "what|which|show|read|list my|tell me|do i have|any|kya|kaun|dikhao|batao|sunao|क्या|दिखाओ|बताओ|सुनाओ|कौन|ki|kي|dekhao|bolo|poro|কী|কি|দেখাও|বলো|পড়ো|শোনাও|^(?:mere|meri|मेरे|मेरी|amar|আমার|my)");
def('reminders', 'reminders?|रिमाइंडर|রিমাইন্ডার'); def('notes', 'notes?|नोट\\S*|নোট\\S*'); def('todos', 'to-do|todos?|to do list|(?:my|show|read) to do|(?:my|meri|mera|amar|the|shopping) (?:\\S+ )?list|list (?:dikhao|dekhao|batao|bolo|padho|sunao|poro)|लिस्ट|सूची|লিস্ট|তালিকা');
def('brief', "^(?:good (?:morning|afternoon|evening)|(?:my |daily |morning )?brief(?:ing)?|(?:what(?:'s| is| does) )?my day(?: look like| today)?|how(?:'s| is) my day|what(?:'s| is) (?:on |up )?(?:for )?today|what do i have today|suprabhat|shubh prabhat|सुप्रभात|शुभ प्रभात|aaj ka din.*|mera din.*|aaj kya (?:hai|kya hai)|आज का दिन.*|मेरा दिन.*|आज क्या है|आज क्या क्या है|suprobhat|shuvo sokal|সুপ্রভাত|শুভ সকাল|aj(?:ker|ke)? (?:din|ki ache|ki ki ache).*|আজকের দিন.*|আজ কী আছে|আজ কি আছে|আজ কী কী আছে|aaj (?:mujhe |mera )?kya (?:kya )?(?:karna|kaam) hai|आज (?:मुझे )?क्या (?:क्या )?(?:करना|काम) है|আজ (?:আমার )?কী (?:কী )?(?:কাজ|করতে হবে).*|aj (?:amar )?ki (?:ki )?(?:kaj|korte hobe).*)$");
def('torch', 'torch|flash ?light|टॉर्च|टार्च|টর্চ'); def('off', w("off|band|bandh|बंद|bondho|bondo|বন্ধ|nebhao|nibhao|nibhiye|নেভাও|নিভিয়ে|बुझा\\S*|bujha\\S*"));
def('volume', 'volume|awaaz|awaz|aawaz|आवाज़|आवाज|वॉल्यूम|वॉल्यूम|awaj|আওয়াজ|ভলিউম|sound');
def('full', w('full|max|maximum|फुल|পুরো|puro')); def('silent', "(?:phone|mobile|फोन|मोबाइल|ফোন|মোবাইল).*(?:silent|साइलेंट|সাইলেন্ট)|^(?:be )?silent(?: mode)?(?: on)?$"); def('loud', '^(?:make it |a bit |a little )?(louder|quieter|softer)$');
def('up', "up|louder|increase|raise|badha\\S*|बढ़ा\\S*|bara\\S*|বাড়া\\S*|zyada|tez|तेज|jore|জোরে"); def('down', "down|lower|quieter|decrease|reduce|kam|कम|ghata\\S*|घटा\\S*|koma\\S*|কমা\\S*|dheere|धीरे|aste|আস্তে"); def('mute', "mute|silent|silence");
def('battery', 'battery|बैटरी|ব্যাটারি|(?:charge|चार्ज|চার্জ).*(?:kitn|कितन|koto|কত|left)|how much charge');
def('camera', "^(?:open (?:the )?)?camera$|take (?:a |my )?(?:photo|picture|selfie|pic)|(?:photo|फोटो|ছবি|chobi|selfie|सेल्फी|সেলফি).*(?:khi?nch|kheech|खींच|tol|তোল)|कैमरा|ক্যামেরা|camera (?:kholo|khol do|khulo|chalu)");
def('wifi', "wi-?fi|वाई-?फाई|वाईफ़ाई|ওয়াই-?ফাই"); def('bluetooth', 'blue ?tooth|ब्लूटूथ|ব্লুটুথ'); def('switch', "on|off|turn|switch|settings?|open|connect|chalu|band|kholo|on karo|चालू|बंद|खोलो|ऑन|ऑफ|kore dao|koro|চালু|বন্ধ|খোলো|অন|অফ");
def('time', "what(?:'s| is)? (?:the )?time|time is it|kitne baj\\S*|kya time|time kya|कितने बजे (?:हैं|है)|टाइम क्या|समय क्या|क्या समय|क्या टाइम|koyta baje|kota baje|কটা বাজে|কয়টা বাজে|সময় কত|কয় টা বাজে|ক টা বাজে|^time$");
def('date', "what(?:'s| is)? (?:the |today's )?(?:date|day)|today's date|what day|which day|kya tarikh|kya tareekh|aaj kaun|kaun sa din|तारीख क्या|क्या तारीख|कौन सा दिन|आज कौन|tarikh kya|tareekh kya|koto tarikh|ki bar|কত তারিখ|কী বার|কি বার|^date$");
def('weather', 'weather|mausam|मौसम|abohawa|আবহাওয়া|(?:will it|is it going to) rain'); def('near', "^(?:where is |find |show |show me )?(?:the |a |an )?(?:nearest|closest)\\s+(.+)$|^(?:find |show |show me |any )?(?:an? )?(.+?)\\s+(?:near me|nearby|near here|aas ?paas|आसपास|आस पास|kachhakachhi|কাছাকাছি)$");
def('pcdoing', `(?:what|kya|क्या|ki|কী|কি|status).*${PC}.*(?:doing|kar raha|कर रहा|korche|করছে|status)|^${PC} status$|^(?:mera |मेरा |amar |আমার )?${PC} (?:kya kar raha|क्या कर रहा|ki korche|কী করছে|কি করছে).*`);
def('who', "^(?:who are you|what are you|what's your name|what is your name|tum kaun ho|aap kaun (?:ho|hain)|tumhara naam kya hai|तुम कौन हो|आप कौन हैं|तुम्हारा नाम क्या है|tumi ke|তুমি কে|আপনি কে|তোমার নাম কী)$");
def('night', "^(?:good night|shubh ratri|शुभ रात्रि|shuvo ratri|শুভ রাত্রি|bye|goodbye|see you|alvida|अलविदा|tata)$");
def('dir', "^(?:directions? to|navigate to|take me to|way to|route to|how do i get to|how to reach)\\s+(.+)$|^(.+?)\\s+(?:ka rasta|का रास्ता|jane ka rasta|जाने का रास्ता|er rasta|jaoar rasta|এর রাস্তা|যাওয়ার রাস্তা)(?:\\s+\\S+){0,2}$");
def('play1', "^play\\s+(.+?)(?:\\s+(?:on|in)\\s+youtube)?$"); def('play2', "^(?:youtube (?:par|pe|पर|e|এ)\\s+|यूट्यूब (?:पर|में)\\s+|ইউটিউবে\\s+)?(.+?)\\s+(?:bajao|baja do|sunao|chalao|chala do|बजाओ|बजा दो|सुनाओ|चलाओ|चला दो|বাজাও|বাজিয়ে দাও|শোনাও|চালাও)$");
def('find1', "^(?:search|google|look up|find|search for|search up)\\s+(?:for\\s+)?(.+?)(?:\\s+(?:on|in)\\s+(google|youtube|maps|wikipedia|the web|the internet|play store))?$");
def('find2', "^(?:(google|youtube|गूगल|यूट्यूब|গুগলে?|ইউটিউবে?)\\s*(?:par|pe|पर|में|e|এ|ে)?\\s+)?(.+?)\\s+(?:(?:ke baare mein|के बारे में|somporke|সম্পর্কে)\\s+)?(?:search karo|search kar do|dhundho|dhoondo|dhundo|khojo|सर्च करो|सर्च कर दो|ढूंढो|ढूँढो|खोजो|search koro|khojo|khuje dao|সার্চ করো|খোঁজো|খুঁজে দাও|খোঁজ)$");
def('open1', "^(?:open|launch|start|go to|run|open up)\\s+(?:the |my )?(.+?)(?:\\s+app)?$");
def('open2', "^(.+?)\\s+(?:kholo|khol do|khol|kholna|kholiye|chalu karo|chalu kar do|open karo|open kar do|start karo|खोलो|खोल दो|खोलिए|खोलें|खोल|चालू करो|चालू कर दो|ओपन करो|ओपन कर दो|khulo|khule dao|khul|chalu koro|open koro|খোলো|খুলে দাও|খুলুন|খোল|চালু করো|চালু করে দাও|ওপেন করো)$");
def('help', "^(?:help|what can you do|what do you do|how do you work|tum kya kar sakte ho|kya kar sakte ho|aap kya kar sakte (?:ho|hain)|तुम क्या कर सकते हो|आप क्या कर सकते हैं|क्या कर सकते हो|मदद|tumi ki korte paro|ki korte paro|তুমি কী করতে পারো|আপনি কী করতে পারেন|কী করতে পারো|সাহায্য)$");
def('hello', "^(?:hi|hello|hey|namaste|namaskar|नमस्ते|नमस्कार|nomoskar|নমস্কার|হ্যালো|हेलो|हैलो|assalamu alaikum|salaam|thank you|thanks|dhanyavad|shukriya|धन्यवाद|शुक्रिया|dhonnobad|ধন্যবাদ)$");
def('patient', "(?<=^|\\s)(?:patients?|bed (?:no\\.? |number )?\\d+|ward \\d+|uhid|mrn|mareez|marij|rogi|rugi)(?=\\s|$)|मरीज|मरीज़|रोगी|রোগী|রুগী|রুগি");

function mean(t, now) {
  let m;
  if (!t) return { do: 'nothing' };
  if (RE.stop.test(t)) return { do: 'stop' };
  if (RE.pcdoing.test(t)) return { do: 'pcstatus' };
  if ((m = t.match(RE.pc1)) || (m = t.match(RE.pc2))) { const want = mean(m[1], now); return { do: 'pc', order: english(want) || m[1], want }; }
  if (RE.brief.test(t)) return { do: 'brief' };
  if (RE.help.test(t)) return { do: 'help' };
  if (RE.hello.test(t)) return { do: 'hello' };
  if (RE.who.test(t)) return { do: 'who' };
  if (RE.night.test(t)) return { do: 'night' };
  if (RE.silent.test(t)) return { do: 'settings', what: 'sound' };  // ringing or not is the person's switch
  if ((m = t.match(RE.loud))) return { do: 'volume', by: m[1] === 'louder' ? 1 : -1 };
  const isTodo = (m = t.match(RE.todo0)) || (m = t.match(RE.todo1)) || (m = t.match(RE.todo2));
  if (isTodo) return { do: 'todo', text: trim(m[1] || m[2]) };
  if (RE.cancel.test(t) && !RE.remind.test(t.replace(/reminders?/, '')) && t.split(' ').length <= 6) {
    if (RE.alarm.test(t) || RE.timer.test(t)) return { do: 'clock' };  // the phone's own clock has them
    if (RE.reminders.test(t)) return { do: 'show', what: 'reminders' };
  }
  if (RE.timer.test(t)) { const s = duration(t); return s > 0 ? { do: 'timer', seconds: s } : { do: 'timer' }; }
  if (RE.alarm.test(t)) {
    const x = when(t, now), text = trim(x.left.replace(rx(RE.alarm.source, 'gu'), ' ').replace(rx(w('i|up|set|an?|lagao|laga|do|লাগাও|দাও|বাজাও|start|chalu|off|on|please|সেট|सेट'), 'gu'), ' ').replace(/\s+/g, ' ').trim());
    return x.at ? { do: 'alarm', at: x.at, text } : { do: 'alarm', text };
  }
  if (RE.remind.test(t)) {
    if (RE.ask.test(t) && !when(t, now).at && /reminders\b|मेरे|আমার|mere|amar|dikhao|दिखाओ|দেখাও/.test(t)) return { do: 'show', what: 'reminders' };
    const daily = RE.every.test(t), weekly = !daily && RE.weekly.test(t) && WEEK.some(x => rx(w(x)).test(t));
    const x = when((daily ? t.replace(RE.every, ' ') : weekly ? t.replace(RE.weekly, ' ') : t).replace(/\s+/g, ' ').trim(), now), text = trim(x.left.replace(rx(RE.remind.source, 'gu'), ' ').replace(/\s+/g, ' ').trim());
    const out = x.at ? { do: 'remind', at: x.at + (x.open && new Date(x.at).getHours() < 7 ? 12 * HOUR : 0), text } : { do: 'remind', text };  // "at 5" for a job means the afternoon
    if (daily || weekly) out.every = daily ? 'day' : 'week';
    return out;
  }
  const by = /whatsapp|व्हाट्स|হোয়াটস/.test(t) ? 'whatsapp' : 'sms';
  if ((m = t.match(RE.msg1))) return { do: 'message', who: trim(m[1].replace(/ on whatsapp$/, '')), text: m[2], by };
  if ((m = t.match(RE.msg3)) && !/^(?:open|search|play)\b/.test(t)) return { do: 'message', who: trim(m[1]), text: (m[2] || '').trim(), by };
  if ((m = t.match(RE.tell))) return { do: 'message', who: trim(m[1]), text: m[2].trim(), by };
  if ((m = t.match(RE.msg2)) && !/^(?:kholo|khol do|khol|खोलो|খোলো|khulo|khule dao)$/.test(m[1])) return { do: 'message', words: m[1].replace(/ on whatsapp$/, ''), by };
  if ((m = t.match(RE.call0)) || (m = t.match(RE.call1)) || (m = t.match(RE.call2))) return { do: 'call', who: trim(m[1]) };
  if ((m = t.match(RE.note1)) || (m = t.match(RE.note2))) return { do: 'note', text: m[1].trim() };
  if (RE.torch.test(t)) return { do: 'torch', on: !RE.off.test(t) };
  if (RE.volume.test(t)) { const p = t.match(/(\d{1,3})/); return RE.mute.test(t) ? { do: 'volume', to: 0 } : p && +p[1] <= 100 ? { do: 'volume', to: +p[1] } : RE.full.test(t) ? { do: 'volume', to: 100 } : RE.down.test(t) ? { do: 'volume', by: -1 } : RE.up.test(t) ? { do: 'volume', by: 1 } : { do: 'volume' }; }
  if (/^(?:mute|unmute)$/.test(t)) return t === 'mute' ? { do: 'volume', to: 0 } : { do: 'volume', to: 40 };
  if (RE.battery.test(t)) return { do: 'battery' };
  if (RE.camera.test(t)) return { do: 'camera' };
  if (RE.wifi.test(t) && RE.switch.test(t)) return { do: 'settings', what: 'wifi' };
  if (RE.bluetooth.test(t) && RE.switch.test(t)) return { do: 'settings', what: 'bluetooth' };
  if (RE.time.test(t)) return { do: 'time' };
  if (RE.date.test(t)) { const x = when(t, now); return x.at && !x.exact ? { do: 'date', at: x.at } : { do: 'date' }; }
  if (RE.ask.test(t) && t.split(' ').length <= 9) for (const [k, what] of [['reminders', 'reminders'], ['notes', 'notes'], ['todos', 'todo']]) if (RE[k].test(t)) return { do: 'show', what };
  const u = units(t); if (u) return { do: 'answer', kind: 'unit', from: u.from, value: show(u.value), unit: u.unit };
  const s = sum(t); if (s !== null) { const v = show(s); return v === null ? { do: 'answer', kind: 'none' } : { do: 'answer', kind: 'sum', value: v }; }
  const out = (where, text) => RE.patient.test(text) ? { do: 'held' } : { do: 'search', where, text };
  if ((m = t.match(RE.near))) return out('maps', trim(m[1] || m[2]));
  if (RE.weather.test(t)) return out('google', t);
  if ((m = t.match(RE.dir))) return out('maps', trim(m[1] || m[2]));
  if ((m = t.match(RE.find1))) return out(/youtube/.test(m[2]) ? 'youtube' : /maps/.test(m[2]) ? 'maps' : /play store/.test(m[2]) ? 'store' : 'google', m[1]);
  if ((m = t.match(RE.find2))) return out(m[1] && rx('youtube|यूट्यूब|ইউটিউব').test(m[1]) ? 'youtube' : 'google', m[2]);
  if ((m = t.match(RE.open1)) || (m = t.match(RE.open2))) return { do: 'open', app: trim(m[1]) || m[1] };
  if ((m = t.match(RE.play1)) || (m = t.match(RE.play2))) return APP[m[1]] || Object.values(APP).includes(m[1]) ? { do: 'open', app: m[1] } : out('youtube', m[1]);
  return { do: 'unknown', text: t };
}

/* JARVIS on the PC understands English; what was understood here is told to it in English. */
function english(x) {
  if (x.do === 'open') return `open ${latin(x.app)}`;
  if (x.do === 'stop') return 'stop';
  if (x.do === 'volume') return x.to !== undefined ? `set volume to ${x.to}` : x.by > 0 ? 'volume up' : 'volume down';
  if (x.do === 'remind' && x.at && x.text && !x.every && x.at - Date.now() < 864e5 - 6e4) {  // the PC takes "at 7:05 pm" for the next one that comes
    const d = new Date(x.at), h = d.getHours();
    return `remind me to ${x.text} at ${h % 12 || 12}:${String(d.getMinutes()).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}`;
  }
  return '';
}

// ------------------------------------------------------------------ names of apps and people
const DEVA = { 'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'i', 'उ': 'u', 'ऊ': 'u', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'ऑ': 'o', 'ा': 'aa', 'ि': 'i', 'ी': 'i', 'ु': 'u', 'ू': 'u', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॉ': 'o', 'ं': 'n', 'ँ': '', 'ः': '', 'ृ': 'ri',
  'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n', 'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n', 'प': 'p', 'फ': 'f', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h' };
const BENG = { 'অ': 'o', 'আ': 'a', 'ই': 'i', 'ঈ': 'i', 'উ': 'u', 'ঊ': 'u', 'এ': 'e', 'ঐ': 'oi', 'ও': 'o', 'ঔ': 'ou', 'া': 'a', 'ি': 'i', 'ী': 'i', 'ু': 'u', 'ূ': 'u', 'ে': 'e', 'ৈ': 'oi', 'ো': 'o', 'ৌ': 'ou', 'ং': 'n', 'ঁ': '', 'ঃ': '', 'ৃ': 'ri', 'ৎ': 't',
  'ক': 'k', 'খ': 'kh', 'গ': 'g', 'ঘ': 'gh', 'ঙ': 'ng', 'চ': 'ch', 'ছ': 'chh', 'জ': 'j', 'ঝ': 'jh', 'ঞ': 'n', 'ট': 't', 'ঠ': 'th', 'ড': 'd', 'ঢ': 'dh', 'ণ': 'n', 'ত': 't', 'থ': 'th', 'দ': 'd', 'ধ': 'dh', 'ন': 'n', 'প': 'p', 'ফ': 'f', 'ব': 'b', 'ভ': 'bh', 'ম': 'm', 'য': 'j', 'র': 'r', 'ল': 'l', 'শ': 'sh', 'ষ': 'sh', 'স': 's', 'হ': 'h' };
const APPS = { 'व्हाट्सएप व्हाट्सऐप वॉट्सऐप হোয়াটসঅ্যাপ হোয়াটসএপ': 'whatsapp', 'यूट्यूब ইউটিউব': 'youtube', 'गूगल গুগল': 'google', 'फेसबुक ফেসবুক': 'facebook', 'इंस्टाग्राम ইনস্টাগ্রাম': 'instagram', 'कैमरा ক্যামেরা': 'camera', 'मैप मैप्स नक्शा ম্যাপ ম্যাপস মানচিত্র': 'maps', 'टेलीग्राम টেলিগ্রাম': 'telegram',
  'क्रोम ক্রোম': 'chrome', 'जीमेल জিমেইল জিমেল': 'gmail', 'फोनपे ফোনপে': 'phonepe', 'पेटीएम পেটিএম': 'paytm', 'स्पॉटिफाई স্পটিফাই': 'spotify', 'कैलकुलेटर ক্যালকুলেটর': 'calculator', 'कैलेंडर ক্যালেন্ডার': 'calendar', 'गैलरी গ্যালারি': 'gallery', 'सेटिंग सेटिंग्स সেটিং সেটিংস': 'settings', 'घड़ी ঘড়ি': 'clock',
  'संपर्क कांटेक्ट কন্টাক্ট': 'contacts', 'नोटपैड নোটপ্যাড': 'notepad', 'नेटफ्लिक्स নেটফ্লিক্স': 'netflix', 'अमेज़न अमेजन আমাজন অ্যামাজন': 'amazon', 'फ्लिपकार्ट ফ্লিপকার্ট': 'flipkart' };
const APP = {}; for (const k in APPS) N(k).split(' ').forEach(x => { APP[x] = APPS[k]; });
function latin(s) {
  return N(s).split(' ').map(x => {
    if (APP[x]) return APP[x];
    let out = '', c = [...x.replace(rx('ড়|ঢ়', 'gu'), 'র').replace(rx('য়', 'gu'), 'এ').replace(rx('ड़|ढ़', 'gu'), 'र').replace(rx('ज़', 'gu'), 'ज')];
    c.forEach((ch, i) => {
      const map = DEVA[ch] !== undefined ? DEVA : BENG[ch] !== undefined ? BENG : null;
      if (ch === '्' || ch === '্' || ch === '़' || ch === '়') return;
      if (!map) { out += ch; return; }
      out += map[ch];
      const next = c[i + 1], cons = /[क-हক-হ]/.test(ch);
      if (cons && next && /[क-हক-হंं]/.test(next)) out += map === DEVA ? 'a' : 'o';
    });
    return out;
  }).join(' ');
}
/* the sound of a name, so that "রাহুল", "राहुल" and "Rahul" meet */
const sound = s => latin(s.toLowerCase()).replace(/[^a-z0-9 ]/g, '').replace(/ph/g, 'f').replace(/[vw]/g, 'b').replace(/z/g, 'j').replace(/q|ck?(?!h)/g, 'k').replace(/sh|s/g, 's').replace(/([bcdgjkpt])h+/g, '$1').replace(/[aeiouy]+/g, (v, i) => i === 0 || s[i - 1] === ' ' ? 'a' : '').replace(/(.)\1+/g, '$1').trim();
/* how well `name` fits what was said: 3 the same, 2 begins with it, 1 sounds alike, 0 no */
function fits(name, said) {
  const a = name.toLowerCase().trim(), b = latin(said.toLowerCase()).trim();
  if (!b) return 0;
  if (a === b || a.replace(/\s+/g, '') === b.replace(/\s+/g, '')) return 3;
  if (a.split(/\s+/)[0] === b || a.startsWith(b + ' ') || a.split(/\s+/).includes(b)) return 2;
  const x = sound(a), y = sound(said.toLowerCase());
  return y.length >= 2 && (x === y || x.split(' ').includes(y)) ? 1 : 0;
}

/* "message Priya that I am late": what was written goes on as it was written, not in small letters */
function asSaid(said, text) {
  if (!text) return text;
  const esc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const m = N(String(said)).match(new RegExp(text.split(' ').map(x => /\d{3}/.test(x) ? '\\S*[\\d०-९০-৯]\\S*' : /\d/.test(x) ? '\\S+' : esc(x)).join('[\\s,.!?;:"“”\']+'), 'iu'));
  return m ? m[0] : text;
}
function understand(said, now) {
  const x = mean(clean(said), now || new Date());
  for (const k of ['text', 'who', 'words']) if (x[k]) x[k] = asSaid(said, x[k]);
  return x;
}
const api = { understand, clean, when: (t, now) => when(clean(t), now || new Date()), english, latin, sound, fits };
if (typeof module !== 'undefined') module.exports = api; else root.JarvisUnderstand = api;
})(this);
