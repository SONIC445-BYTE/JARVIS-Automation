/* node phone/test/ask.test.js : what is sent to an online AI and how its answer is read */
'use strict';
const assert = require('assert'), A = require('../web/ask.js'), R = require('../web/rich.js');
let n = 0; const is = (a, b, why) => { assert.deepStrictEqual(a, b, why); n++; };
const o = { service: 'google', model: 'm', effort: 'low', lang: 'hi', now: new Date(2026, 11, 30, 15, 40).getTime(), name: 'Ayan', rules: 'Short.' };
const b = A.body([{ who: 'ai', text: 'old' }, { who: 'me', text: 'hello' }, { who: 'ai', text: 'hi' }, { who: 'ai', text: 'opened WhatsApp', local: true }, { who: 'me', text: 'what is it', pics: ['data:image/jpeg;base64,AA'] }], o);
is(b.messages.map(m => m.role), ['system', 'user', 'assistant', 'user']);
is(b.messages[3].content[1], { type: 'image_url', image_url: { url: 'data:image/jpeg;base64,AA' } });
is([b.reasoning_effort, b.stream, /Hindi/.test(b.messages[0].content), /Ayan/.test(b.messages[0].content), /Short\./.test(b.messages[0].content)], ['low', true, true, true, true]);
is(A.body([{ who: 'me', text: 'x', pics: ['data:'] }], { ...o, service: 'groq', plain: true }).messages[1].content, 'x', 'no pictures to a model that has no eyes');
is('reasoning_effort' in A.body([{ who: 'me', text: 'x' }], { ...o, plain: true }), false);
const long = A.body(Array.from({ length: 40 }, (_, i) => ({ who: i % 2 ? 'ai' : 'me', text: 'w'.repeat(2000) })), o); is(long.messages.length < 15 && long.messages[1].role === 'user', true, 'a long talk is cut at the front');
const r = A.reader();
for (const l of [': ping', '', 'data: {"choices":[{"delta":{"role":"assistant","content":"Ko"}}]}', 'data: {"choices":[{"delta":{"content":"lkata।"}}]}', 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}', 'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":40}}', 'data: [DONE]', 'data: {broken']) r.feed(l);
is([r.text, r.end, r.use, r.bad], ['Kolkata।', 'stop', { in: 10, out: 30 }, '']);
const e = A.reader(); e.feed('data: [{"error":{"code":429,"message":"quota"}}]'); is(e.bad, 'limit');
is([[401, ''], [400, 'API key not valid. Please pass a valid API key.'], [429, ''], [404, ''], [400, 'The model `x` has been decommissioned'], [413, ''], [400, 'reasoning_effort is not supported'], [0, ''], [503, ''], [400, 'User location is not supported'], [403, 'User location is not supported for the API use.']].map(x => A.problem(...x)), ['key', 'key', 'limit', 'model', 'model', 'big', 'effort', 'offline', 'busy', 'place', 'place']);
is(A.models('google', JSON.stringify({ data: ['models/gemini-9-flash', 'models/gemini-flash-latest', 'models/gemini-9-flash-image', 'models/embedding-1', 'models/gemini-live-9', 'models/veo-9'].map(id => ({ id })) })), ['gemini-flash-latest', 'gemini-9-flash']);
is(A.models('groq', '{"data":[{"id":"whisper-x"},{"id":"openai/gpt-oss-120b"}]}'), ['openai/gpt-oss-120b']); is(A.models('groq', 'x'), []);
is(A.title('  What is the difference between osmosis and diffusion in simple words?'), 'What is the difference between osmosis…');
is(A.sentences('One. Two is 3.5 long! Thr'), [['One.', 'Two is 3.5 long!'], ' Thr']); is(A.sentences('no end'), [[], 'no end']);
// the page part, with a stand-in for elements
const { h } = require('./page.js');
const show = x => typeof x === 'string' ? x : `<${x.tag}>${x.kids.map(show).join('')}</${x.tag}>`, rich = s => R.rich(s, h, () => {}).map(show).join('');
is(rich('# Head\nOne **two** `x<y` *three*\nfour'), '<h3>Head</h3><p>One <b>two</b> <code>x<y</code> <i>three</i><br></br>four</p>');
is(rich('- a\n- b\n  - c\n- d\n\n1. x\n2. y'), '<ul><li>a</li><li>b<ul><li>c</li></ul></li><li>d</li></ul><ol><li>x</li><li>y</li></ol>');
is(rich('| A | B |\n|---|:--:|\n| 1 | **2** |\n| 3 |\nafter'), '<div><table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>1</td><td><b>2</b></td></tr><tr><td>3</td><td></td></tr></tbody></table></div><p>after</p>');
is(rich('```js\nif (a < b) *x*\n```\n> said\n---\nend'), '<pre><code>if (a < b) *x*</code></pre><blockquote><p>said</p></blockquote><hr></hr><p>end</p>');
is(rich('see [this](https://a.in/b) or [bad](javascript:alert(1)) https://www.b.org/c.'), '<p>see <button>this</button> or [bad](javascript:alert(1)) <button>b.org/c</button>.</p>');
is(rich('```\nnot closed'), '<pre><code>not closed</code></pre>'); is(rich('<img src=x onerror=alert(1)>'), '<p><img src=x onerror=alert(1)></p>');
is(R.spoken('**Hi** [x](https://a.b)\n```\ncode\n```\n- one'), 'Hi x\n \n- one');
const U = require('../web/understand.js');
for (const s of ['Please pass a valid API key.', 'Missing or invalid Authorization header.', 'API key expired. Please renew the API key.', '{"code":400,"status":"UNAUTHENTICATED"}', 'Invalid API Key']) is(A.problem(400, s), 'key', s);
for (const [s, want] of [['what is the time complexity of merge sort', true], ['what is the time', false], ['time kya hua hai', false], ['what is the date of the french revolution', true], ['what is the date next friday', false], ['volume of a sphere formula', true], ['volume 50', false], ['battery how does it work', true], ['how much battery is left', false],
  ['timer in javascript', true], ['set a timer', false], ['set a timer for 5 minutes', false], ['alarm clock history', true], ['set an alarm', false], ['set an alarm at 6 am for history class', false], ['wake me up at 6 for the python class', false], ['set alarm for 7 am tomorrow for sql exam', false], ['set a timer for 20 minutes for java practice', false], ['timer 10 minutes drain the pasta', false], ['set an alarm at 5 pm to call ramesh das about the history exam', false], ['set an alarm for history class', false], ['alarm for history class with ramesh das', false], ['set a timer for the python class', false], ['start the java timer', false],
  ['remind me why i called rahul', false], ['remind me who to call about the biopsy', false], ['can you set an alarm for me', false], ['please could you wake me up', false], ['how much battery do i have left on my phone right now', false], ['can you please tell me what the time is right now', false], ['set the volume to half please', false], ['call dr sharma from city hospital now', false], ['what is the volume of my phone', false], ['what time does the sun rise in kolkata', true], ['why does my battery drain so fast', true], ['what is the volume of a cube', true], ['remind me to call home', false], ['call me rahul das who lives in ghatal', false], ['call rahul', false], ['open whatsapp', false]]) is(A.open(U.understand(s), s), want, s);
for (const [s, want] of [['i have to leave at six so get me up an hour before', true], ['wake me at 6', false], ['wake me 30 minutes before 7 am', true], ['set an alarm at 6 and note that the blue file goes along', true], ['remind me at 5 to call home and buy milk', false], ['remind me at 5 to eat before dinner', false], ['open whatsapp and message rahul', true], ['6 बजे निकलना है, एक घंटा पहले जगा दो', true], ['৬টায় বেরোব, এক ঘণ্টা আগে জাগিয়ে দিও', true], ['set an alarm at 5 pm to call ramesh das about the history exam', false], ['remind me at 5 pm to check the potassium of bed 4 and call the lab', false], ['remind me at 5 pm to call rahul and message priya', false], ['remind me at 8 am to take the tablet 30 minutes before breakfast', false], ['note that my atm pin is 4321 and open the bank app tomorrow', false], ['add milk to my list and call the bank', false], ['remind me an hour before 6 to call home', true], ['i have to leave at six so remind me an hour before', true], ['remind me at 5 to call home and set an alarm for 6', true], ['wake me an hour before six', true], ['open youtube and search lofi', true],
  ['शाम 6 बजे से एक घंटा पहले याद दिलाना दूध लाना है', true], ['शाम 5 बजे याद दिलाना कि खाने से आधा घंटा पहले दवा लेनी है', false], ['সন্ধ্যা ৬টা থেকে এক ঘণ্টা আগে মনে করিয়ে দিও', true]]) is(A.mixed(U.understand(s), s), want, 'mixed: ' + s);
// what the phone can do goes along, and its results only by name
{ const b = A.body([{ who: 'me', text: 'wake me' }, { who: 'ai', text: '', did: [{ name: 'set_alarm', text: 'The alarm rings at 6 for Rahul', ok: true }, { name: 'prepare_call', text: 'Rahul 98300', ok: null }] }, { who: 'me', text: 'thanks' }], o);
  is([b.tools.length, b.tool_choice, b.messages[2].content], [A.TOOLS.length, 'auto', '(set_alarm: done; prepare_call: waiting for the person)'], 'jobs go along'); is(/Rahul/.test(JSON.stringify(b)), false, 'but not what they held');
  is([A.body([{ who: 'me', text: 'x' }], { ...o, bare: true }).tools, /2026-12-30, 15:40/.test(b.messages[0].content)], [undefined, true], 'without jobs; the time of now'); }
{ const r = A.reader(), l = x => 'data: ' + JSON.stringify({ choices: [{ delta: { tool_calls: x } }] });
  r.feed(l([{ index: 0, id: 'a', function: { name: 'set_alarm', arguments: '{"time":' } }])); r.feed(l([{ index: 0, function: { arguments: '"06:00"}' } }])); r.feed(l([{ id: 'b', function: { name: 'battery', arguments: '{}' } }])); r.feed(l([{ index: 2, id: 'c', function: { name: 'format_phone', arguments: '{}' } }, { index: 3, id: 'd', function: { name: 'torch', arguments: '{"on":' } }]));
  is(r.calls, [{ name: 'set_alarm', args: { time: '06:00' } }, { name: 'battery', args: {} }], 'jobs from pieces; unknown and broken ones are left out'); }
is([A.problem(400, 'Function calling is not enabled for this model'), A.problem(400, 'tools is not supported')], ['tools', 'tools'], 'a model without jobs');
{ // the growing answer is drawn like the whole one
  const s = 'One\nline.\n\n- a\n\n- b\n  more\n\n**Bold** start.\n\n1. x\n\n2. y\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```\ncode\n\nmore code\n```\n\nEnd **bold**.\n\n---\n\n> q\n\n12 apples\n\nLast', box = h('div', {}), grow = R.growing(box, h, () => {});
  let wrong = '', first = null, kept = 0; for (let i = 1; i <= s.length; i++) { const t = s.slice(0, i); grow(t); if (box.kids.map(show).join('') !== rich(t)) { wrong = JSON.stringify(t.slice(-30)); break; } if (i === 40) first = box.kids[0]; if (box.kids[0] === first) kept++; }
  is([wrong, kept, s.length - 39], ['', s.length - 39, s.length - 39], 'in pieces like in one'); }
console.log(`${n} of ${n} right`);
