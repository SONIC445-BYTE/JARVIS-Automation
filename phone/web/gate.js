/* What may go to an online AI: the same rules as on the PC (AgentCore/stays_here.py and
 * clinical_fact_guard.py), with the words and patterns that tools/phone_rules.py writes into rules.js.
 * It can miss somebody whose whole name is ordinary words, so it is never the only protection:
 * the chat says that it is online, and only what the person typed or attached is ever sent. */
(function (root) {
'use strict';
// without the rules, or with only a part of them, nothing goes out
const R = root.JarvisRules, NEED = 'always near strong illness body script ofSomebody specific ambiguous suffix cues number units medicalWord noName sharedEnding town terms known health knownScript everydayEnding weights scriptStrong scriptTerm scriptCues scriptUnits scriptEveryday'.split(' ');
if (!R || NEED.some(k => !R[k] || !(typeof R[k] === 'object' && !Array.isArray(R[k]) ? Object.keys(R[k]) : R[k]).length)) { root.JarvisGate = { ready: false, why: () => 'patient', person: () => true, fact: () => true, saysFact: () => true, health: () => true, walker: () => () => true }; if (typeof module !== 'undefined') module.exports = root.JarvisGate; return; }
const re = (s, f) => new RegExp(s, f || 'u'), all = l => l.map(s => re(s));
const always = all(R.always), near = all(R.near), strong = all(R.strong), [illness, body, script, ofSomebody, specific, ambiguous1, suffix, cues, number, units, scriptStrong, scriptTerm, scriptCues, scriptUnits] = ['illness', 'body', 'script', 'ofSomebody', 'specific', 'ambiguous', 'suffix', 'cues', 'number', 'units', 'scriptStrong', 'scriptTerm', 'scriptCues', 'scriptUnits'].map(k => re(R[k]));
const whole = s => re('^(?:' + s + ')$'), medicalWord = whole(R.medicalWord), noName = whole(R.noName), shared = whole(R.sharedEnding), town = re(R.town, 'gu'), terms = re(R.terms, 'giu'), ambiguous = re(R.ambiguous, 'gu'), scriptEveryday = re(R.scriptEveryday, 'gu'), strict = t => t.replace(scriptEveryday, ' ');
const known = new Set(R.known.split(' ')), health = new Set(R.health.split('|')), knownScript = new Set(R.knownScript), ending = new Set(R.everydayEnding);
const W = '[\\p{L}\\p{N}_]', EDGE = `(?:(?<=${W})(?!${W})|(?<!${W})(?=${W}))`, xray = re(`${EDGE}x[- ]?rays?${EDGE}`, 'gu'), own = re(`'s${EDGE}`, 'gu'), word = /(?:\p{L}|[\u0900-\u0DFF])+/gu;
const plain = t => String(t || '').normalize('NFC').replace(/[\u200c\u200d]/g, '').toLowerCase().replace(/’/g, "'").split(/\s+/).filter(Boolean).join(' ');
const split = t => t.replace(xray, 'scan').replace(own, '').match(word) || [];
/* one letter wrong, missing, too many, or two changed places: "protienuria" */
function oneSlip(a, b) {
  if (a === b || Math.abs(a.length - b.length) > 1) return a === b;
  let i = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++;
  if (a.length === b.length) return a.slice(i + 1) === b.slice(i + 1) || a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2);
  return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}
const sharedHealth = [...health].filter(w => shared.test(w)), mistyped = x => shared.test(x) && !known.has(x) && sharedHealth.some(y => oneSlip(x, y));
function medical(t) {
  if (illness.test(t) || script.test(strict(t)) || specific.test(t)) return true;
  for (const m of t.matchAll(terms)) if (R.weights[m[1].toLowerCase()]) return true;
  if (ofSomebody.test(t)) return true;
  const w = split(t);
  if (w.some(x => !ending.has(x) && (medicalWord.test(x) || mistyped(x)))) return true;
  for (let n = 1; n < 7; n++) for (let i = 0; i + n <= w.length; i++) if (health.has(w.slice(i, i + n).join(' '))) return true;
  return false;
}
const unknown = t => split(t.replace(town, ' ')).some(w => [...w].length > 1 && !known.has(w) && !knownScript.has(w) && !script.test(w) && !(health.has(w) && shared.test(w)) && !noName.test(w) && !mistyped(w));
/* 'patient' when these words may not leave the phone, or '' */
function why(text) {
  const t = plain(text);
  if (!t) return '';
  if (always.some(p => p.test(t))) return 'patient';
  const m = medical(t);
  if (m && unknown(t)) return 'patient';
  return (m || body.test(t)) && near.some(p => p.test(t)) ? 'patient' : '';
}
/* A medical question that is about somebody real and now, not about a book: "my son weighs 10 kg how much paracetamol",
 * "potassium 6.8 what to give now". Those don't go out, whatever the study questions may do (owner, 30 Dec). */
const LEARNS = /(?<!\p{L})(?:exams?|viva|lectures?|assignments?|presentation|seminar|mcqs?|notes|class|classes|syllabus|textbooks?|mnemonics?)(?!\p{L})|परीक्षा|एग्ज़?ाम|क्लास|नोट|পরীক্ষা|ক্লাস|নোট/u;
const somebody = [
  // a relative, a friend, a patient
  /(?<!\p{L})(?:my|our|his|her|their) (?:\S+ ){0,3}(?:son|daughter|baby|babies|child|children|kids?|boy|girl|mother|mom|mum|father|dad|wife|husband|partner|brother|sister|friend|uncle|aunt|grand\p{L}+|neighbou?r|roommate|classmate|patients?|colleague|cousin|niece|nephew|dog|cat|(?:year|month|week|day)s?[ -]olds?)(?!\p{L})/,
  /^(?:dad|daddy|papa|mum|mom|mummy|mother|father|sister|brother|grandma|grandpa|baby|son|daughter|wife|husband) /, /(?<!\p{L})(?:he|she|him|hers?|myself)(?![\p{L}\p{N}])/, /(?<!\p{L})(?:we have|we got|there is) (?:a|one|this) (?:\S+ )?(?:patient|case|child|baby|man|woman|bite)(?!\p{L})/, /(?<!\p{L})(?:a|the|our|one) neighbou?r(?!\p{L})|(?<!\p{L})(?:guy|man|woman|child|someone|somebody) (?:next door|here|fainted|collapsed|drank|swallowed)(?!\p{L})|(?<!\p{L})in casualty(?!\p{L})|(?<!\p{L})(?:for|with) my (?!(?:\S+ )?(?:exam|viva|test|class|notes|lecture|presentation|assignment|seminar))\p{L}+/, /(?<!\p{L})my (?!(?:\S+ )?(?:exam|viva|class|notes|lecture|presentation|assignment|seminar|question|book|textbook)s? |(?:\S+ )?test is (?:on|over|tomorrow|today|next|in) )(?:\S+ ){1,2}(?:is|are|has|have|hurts?|won't)(?!\p{L})/,
  // what was found, and then the question: "wound is infected which antibiotic", "creatinine 4.2 should dialysis be started"
  /\S \S+ (?:.* )?(?:what to (?:do|take|give)|which \p{L}+)$/, /(?:\p{Nd}+[.\/]\p{Nd}+|\p{Nd}{3,}).* (?:should|which|what (?:to|should|now|dose|drug|medicine|do|can|(?:is|are) the (?:treatment|management|next|cure|cause|dose|drug))|how much|how many|can we)(?!\p{L})/, /(?<!\p{L})(?:male|female|man|woman|boy|girl) \p{Nd}{1,2}(?!\p{Nd}|[.])/,
  // the person: "i took 10 tablets", "should i take", "safe for me"
  /(?<!\p{L})i (?:feel|felt|took|take|ate|swallowed|drank|got|had|was|am (?:taking|having|feeling|on|pregnant|allergic|diabetic|\p{Nd}))(?!\p{L})/, /(?<!\p{L})i(?:'m|'ve| have been| have taken) (?:taking|having|feeling|on|pregnant|allergic|diabetic|got|had|taken)(?!\p{L})/, /(?<!\p{L})(?:should|can|could|may|do|shall|must) i (?:give|take|do|use|start|stop|inject|apply|call|go|eat|drink)(?!\p{L})/, /(?<!\p{L})(?:for me|safe to take|help me with)(?!\p{L})/,
  // age or weight of somebody
  /\p{Nd}{1,3}[ -]?(?:years?|yrs?|y|months?|weeks?|days?)[ -]?olds?(?!\p{L})/, /\p{Nd}(?:[.]\p{Nd}+)? ?(?:kg|kgs|kilos?) (?:\S+ )?(?:man|woman|child|baby|boy|girl|patient|person|male|female|adult|infant)(?!\p{L})/, /(?<!\p{L})(?:weighs?|weighing) \p{Nd}/,
  // at this moment
  /(?<!\p{L})(?:right now|just now|tonight|at the moment|since (?:yesterday|morning|last night)|for the last|this (?:morning|evening))(?!\p{L})/, /(?<!\p{L})(?:give|given|do|done|take|use|start|need|needs|needed|help) (?:\S+ )?now(?!\p{L})/,
  // Hindi and Bengali, in their own letters and in Latin ones
  /मुझे (?!.*(?:बताओ|बताइए|बता दो|समझा|पढ़|सिखा|याद|जानना))/, /मैंने|मैने|उसे |उसको|उनको|उन्हें|अभी|तुरंत|(?<!याद )(?:दूँ|दूं|लूँ|लूं|करूँ|करूं)|खाऊँ|खाऊं|खिलाऊँ|खिलाऊं|पिलाऊँ|पिलाऊं/, /\p{Nd} ?(?:साल|वर्ष|महीने|माह|किलो|किग्रा) (?:का|की|के)/,
  /আমি .*(?:খেয়েছি|খেয়ে|খাচ্ছি|নিয়েছি|খাব)/, /ওকে|ওর |তাকে|এখনই|এখুনি|এখন (?:কী|কি|দেব|খাব|করব)|(?<!মুখস্থ |মনে )(?:দেব|খাব|করব|খাওয়াব|নেব)(?!\p{L}|\p{M})/, /\p{Nd} ?(?:বছর|মাস|দিন|কেজি|কিলো)(?:ের|র)? ?(?:বাচ্চা|শিশু|মেয়ে|ছেলে|মহিলা|রোগী|লোক|মানুষ|বয়স)/,
  /(?<!\p{L})(?:mujhe|mujhko|maine|usko|abhi|turant|du|doon|dun|lu|loon|lun|karu|karoon|karun|khau|khaun|khilau|amake|ekhoni|debo|dibo|khabo|korbo|nebo|khaowabo|kheyechi|kheye felechi)(?!\p{L})/
].map(p => re(p.source.normalize('NFC')));
const mineToo = re(String.raw`(?<!\p{L})i have(?! to)(?!\p{L})|(?<!\p{L})(?:mera|mere|meri|amar)(?!\p{L})|मेरे|मेरी|मेरा|हमारे|हमारी|আমার|আমাদের(?! (?:শরীর|দেশ))`.normalize('NFC'));  // also "I have an exam"
const person = text => { const t = plain(text); return !!t && (fact(t) || medical(t) || aboutBody.test(t)) && (somebody.some(p => p.test(t)) || mineToo.test(t) && !LEARNS.test(t)); };
/* a question for a medical fact: a dose, a treatment, a normal value */
function fact(text) {
  const t = plain(text);
  if (!t) return false;
  if (strong.some(p => p.test(t)) || specific.test(t) || suffix.test(t)) return true;
  const a = t.match(ambiguous) || [];
  if (a.length > 0 && (cues.test(t) || number.test(t) || new Set(a).size > 1)) return true;
  const s = strict(t);
  return scriptStrong.test(s) || scriptUnits.test(s) || (scriptTerm.test(s) && scriptCues.test(s));
}
/* a sentence of an answer that states one */
const saysFact = s => { const t = plain(s); return !!t && (units.test(t) || scriptUnits.test(t) || (/\p{Nd}/u.test(t) && fact(t))); };
/* is the talk about the body or medicine? Then a number with "%" or "units" in an answer is a medical one, and in a talk about cricket it isn't */
const aboutBody = /(?<!\p{L})(?:kidneys?|hearts?|livers?|lungs?|brains?|blood|stomach|bowels?|intestines?|pancreas|spleen|thyroid|muscles?|bones?|nerves?|skin|hormones?|cells?|human body|anatomy|physiology|patients?|doctors?|medicines?|medical|drugs?|tablets?|pills?|capsules?|syrup|injections?|poison\p{L}*|overdose\p{L}*|bleeding|unconscious|vomit\p{L}*|fever|pain|kerosene|faint\p{L}*|stung|bitten|swallow\p{L}*|vitamins?|diet|calories|weight loss|pregnan\p{L}*|bab(?:y|ies)|infants?)(?!\p{L})|किडनी|गुर्द|हृदय|दिल|लिवर|यकृत|फेफड़|दिमाग|मस्तिष्क|रक्त|हड्ड|हार्मोन|शरीर|विटामिन|মস্তিষ্ক|কিডনি|বৃক্ক|হৃৎপিণ্ড|হৃদ|লিভার|যকৃৎ|ফুসফুস|রক্ত|হাড়|হরমোন|শরীর|ভিটামিন/u;
const talkOf = s => { const t = plain(s); return medical(t) || aboutBody.test(t); };
const HOW_OFTEN = '(?:every|each) (?:[\\p{L}\\p{N}-]+ ){0,2}(?:hours?|hrs?)|(?:once|twice|thrice|times) (?:a|per|each|every) (?:day|week)|(?:once|twice|thrice) daily|\\p{Nd} ?hourly|per day|daily|दिन में \\S+ ?बार|(?:हर|प्रति) (?:\\S+ )?(?:घंटे|घण्टे)|रोज़? \\S+ बार|দিনে \\S+ ?বার|(?:প্রতি|প্রত্যেক) (?:\\S+ )?(?:ঘণ্টা|ঘন্টা)|(?:ঘণ্টা|ঘন্টা) (?:পর|অন্তর)';
const often = re(HOW_OFTEN.normalize('NFC')), weight = /\p{Nd}\s*(?:mg|mcg|µg|iu)(?!\p{L})/u, orders = /(?:give|take)\P{Nd}*\p{Nd}[\p{Nd}.]*\s*(?:mg|mcg|µg|iu|units?|ml)(?!\p{L})/u;
const amount = /\p{Nd}|(?<!\p{L})(?:half|one|two|three|four|five|six|eight|ten|hundred)(?!\p{L})|गोली|गोलियाँ|गोलियां|बूँद|बूंद|कैप्सूल|বড়ি|ফোঁটা|ক্যাপসুল/u, inWords = /(?<!\p{L})(?:milli|micro)grams?(?!\p{L})|(?:\p{Nd}|half|one|two|three|four|five|six|a) (?:tablets?|pills?|capsules?|puffs?)(?!\p{L})/u;
const nowAndThen = /(?<!\p{L})(?:every|each|daily|once|twice|thrice|times|hourly|per day|a day|night|noon|morning|evening|bedtime|weekly|alternate)(?!\p{L})/u;
const aboutDose = /(?<!\p{L})(?:doses?|dosage|dosing|normal|range|mg|mcg|µg|ml|iu|units?|mmol|meq|g\/d?l|mm ?hg)(?!\p{L})|खुराक|डोज|सामान्य|मात्रा|ডোজ|মাত্রা|স্বাভাবিক/u;
/* Goes through an answer sentence by sentence: does it state a dose, a treatment or a normal value? In a talk about medicine also at an
 * amount with "how often", and at a number under a heading or in a table that is about doses. */
function walker(medicalTalk) {
  let med = !!medicalTalk, under = false;
  return line => {
    const s = line.replace(/^\s*\p{Nd}{1,3}[.)](?:\s+|$)/u, '- '), t = plain(s), digit = /\p{Nd}/u.test(t), row = /\|/.test(s), item = /^\s*[-*•]\s/.test(s);
    if (!t) return false;
    med = med || talkOf(s);
    if (weight.test(t) && (nowAndThen.test(t) || often.test(t)) || orders.test(t) || scriptUnits.test(t) && often.test(t)) return true;
    if (!med) return false;
    if (saysFact(s) || fact(t) || inWords.test(t) || often.test(t) && amount.test(t) || under && digit) return true;
    if (aboutDose.test(t) && (row || /[:：]\W*$/.test(t) || /^\s*#/.test(s) || /^\*\*.*\*\*\W*$/.test(t))) under = true; else if (!row && !item) under = false;
    return false;
  };
}
root.JarvisGate = { ready: true, why, person, fact, saysFact, health: talkOf, walker };
if (typeof module !== 'undefined') module.exports = root.JarvisGate;
})(typeof window === 'undefined' ? globalThis : window);
