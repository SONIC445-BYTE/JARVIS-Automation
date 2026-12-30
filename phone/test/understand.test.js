/* node phone/test/understand.test.js : sentences as people say them, each with what must be understood. */
const { understand, fits, latin } = require('../web/understand.js');
const NOW = new Date(2026, 11, 29, 10, 15);  // a Tuesday morning
const D = (day, h, m = 0) => new Date(2026, 11, day, h, m).getTime();
const T = [
  // reminders
  ['remind me to call the lab at 5', { do: 'remind', text: 'call the lab', at: D(29, 17) }], ['Jarvis, remind me at 5:30 pm to check the drip', { do: 'remind', text: 'check the drip', at: D(29, 17, 30) }],
  ['remind me in 10 minutes to turn off the gas', { do: 'remind', text: 'turn off the gas', at: D(29, 10, 25) }], ['remind me tomorrow morning to pay the fees', { do: 'remind', text: 'pay the fees', at: D(30, 8) }],
  ['set a reminder for the pathology class on friday at 9', { do: 'remind', text: 'pathology class', at: D(32, 9) }], ['remind me to buy milk', { do: 'remind', text: 'buy milk', at: undefined }],
  ['remind me about the exam on 5 january', { do: 'remind', text: 'exam', at: D(36, 9) }], ['remind me at half past six to eat', { do: 'remind', text: 'eat', at: D(29, 18, 30) }], ['remind me tonight to charge the phone', { do: 'remind', text: 'charge the phone', at: D(29, 21) }],
  ['kal subah 8 baje dawa lene ki yaad dilana', { do: 'remind', text: 'dawa lene', at: D(30, 8) }], ['mujhe shaam 5 baje maa ko phone karne ki yaad dilao', { do: 'remind', text: 'maa ko phone karne', at: D(29, 17) }],
  ['मुझे कल सुबह आठ बजे दवा लेने की याद दिलाना', { do: 'remind', text: 'दवा लेने', at: D(30, 8) }], ['दस मिनट बाद गैस बंद करने की याद दिलाओ', { do: 'remind', text: 'गैस बंद करने', at: D(29, 10, 25) }],
  ['साढ़े पांच बजे क्लास की याद दिला देना', { do: 'remind', text: 'क्लास', at: D(29, 17, 30) }], ['रात नौ बजे मुझे दूध लाने की याद दिला दो', { do: 'remind', text: 'दूध लाने', at: D(29, 21) }],
  ['amake kal sokal 8 tay oshudh khete mone koriye dio', { do: 'remind', text: 'oshudh khete', at: D(30, 8) }], ['আমাকে কাল সকাল আটটায় ওষুধ খেতে মনে করিয়ে দিও', { do: 'remind', text: 'ওষুধ খেতে', at: D(30, 8) }],
  ['১০ মিনিট পরে গ্যাস বন্ধ করতে মনে করিয়ে দাও', { do: 'remind', text: 'গ্যাস বন্ধ করতে', at: D(29, 10, 25) }], ['বিকেল সাড়ে পাঁচটায় মাকে ফোন করার কথা মনে করিয়ে দাও', { do: 'remind', text: 'মাকে ফোন করার কথা', at: D(29, 17, 30) }],
  ['পরশু দুপুর ২টায় ক্লাস মনে করিয়ে দিও', { do: 'remind', text: 'ক্লাস', at: D(31, 14) }], ['shukrobar sokal 10 tay class ache mone korie dio', { do: 'remind', text: 'class ache', at: D(32, 10) }],
  // alarms and timers
  ['set an alarm for 6', { do: 'alarm', at: D(29, 18) }], ['wake me up at 6 am', { do: 'alarm', at: D(30, 6) }], ['wake me up tomorrow at 6:15 in the morning', { do: 'alarm', at: D(30, 6, 15) }], ['alarm for quarter to seven in the evening', { do: 'alarm', at: D(29, 18, 45) }],
  ['subah 6 baje ka alarm lagao', { do: 'alarm', at: D(30, 6) }], ['सुबह छह बजे का अलार्म लगाओ', { do: 'alarm', at: D(30, 6) }], ['mujhe kal subah 5 baje jaga dena', { do: 'alarm', at: D(30, 5) }], ['sokal 6 tar alarm dao', { do: 'alarm', at: D(30, 6) }],
  ['সকাল ছয়টার অ্যালার্ম দাও', { do: 'alarm', at: D(30, 6) }], ['কাল ভোর ৫টায় ডেকে দিও', { do: 'alarm', at: D(30, 5) }], ['set an alarm', { do: 'alarm', at: undefined }], ['raat 2 baje ka alarm lagao', { do: 'alarm', at: D(30, 2) }],
  ['set a timer for 10 minutes', { do: 'timer', seconds: 600 }], ['timer 1 hour 20 minutes', { do: 'timer', seconds: 4800 }], ['half an hour timer', { do: 'timer', seconds: 1800 }], ['5 minute ka timer lagao', { do: 'timer', seconds: 300 }], ['पांच मिनट का टाइमर लगाओ', { do: 'timer', seconds: 300 }],
  ['দশ মিনিটের টাইমার দাও', { do: 'timer', seconds: 600 }], ['ek ghante ka timer', { do: 'timer', seconds: 3600 }], ['set a timer', { do: 'timer', seconds: undefined }],
  // calls and messages
  ['call rahul', { do: 'call', who: 'rahul' }], ['Call Dr. Sen please', { do: 'call', who: 'dr. sen' }], ['maa ko phone karo', { do: 'call', who: 'maa' }], ['राहुल को फोन करो', { do: 'call', who: 'राहुल' }], ['রাহুলকে ফোন করো', { do: 'call', who: 'রাহুল' }], ['rahul ke call koro', { do: 'call', who: 'rahul' }],
  ['call 98300 12345', { do: 'call', who: '98300 12345' }], ['message rahul that i am late', { do: 'message', who: 'rahul', text: 'i am late', by: 'sms' }], ['send a whatsapp message to priya saying happy birthday', { do: 'message', who: 'priya', text: 'happy birthday', by: 'whatsapp' }],
  ['rahul ko message karo ki main late hoon', { do: 'message', who: 'rahul', text: 'main late hoon', by: 'sms' }], ['प्रिया को व्हाट्सएप पर मैसेज भेजो कि मैं आ रहा हूं', { do: 'message', who: 'प्रिया', text: 'मैं आ रहा हूं', by: 'whatsapp' }],
  ['রাহুলকে মেসেজ পাঠাও যে আমি দেরি করব', { do: 'message', who: 'রাহুল', text: 'আমি দেরি করব', by: 'sms' }], ['text rahul i am late', { do: 'message', words: 'rahul i am late', by: 'sms' }],
  // apps, search, play
  ['open whatsapp', { do: 'open', app: 'whatsapp' }], ['whatsapp kholo', { do: 'open', app: 'whatsapp' }], ['यूट्यूब खोलो', { do: 'open', app: 'यूट्यूब' }], ['ফেসবুক খুলে দাও', { do: 'open', app: 'ফেসবুক' }], ['launch the calculator app', { do: 'open', app: 'calculator' }], ['open google maps', { do: 'open', app: 'google maps' }],
  ['search for dengue guidelines', { do: 'search', where: 'google', text: 'dengue guidelines' }], ['search lofi music on youtube', { do: 'search', where: 'youtube', text: 'lofi music' }], ['play tum hi ho on youtube', { do: 'search', where: 'youtube', text: 'tum hi ho' }], ['arijit singh ke gaane bajao', { do: 'search', where: 'youtube', text: 'arijit singh ke gaane' }],
  ['डेंगू के लक्षण सर्च करो', { do: 'search', where: 'google', text: 'डेंगू के लक्षण' }], ['গুগলে ডেঙ্গুর লক্ষণ খোঁজো', { do: 'search', where: 'google', text: 'ডেঙ্গুর লক্ষণ' }], ['রবীন্দ্রসঙ্গীত বাজাও', { do: 'search', where: 'youtube', text: 'রবীন্দ্রসঙ্গীত' }], ['directions to howrah station', { do: 'search', where: 'maps', text: 'howrah station' }],
  ['search for patient rahul das creatinine', { do: 'held' }], ['google bed 4 potassium', { do: 'held' }], ['রোগী রাহুল দাস সার্চ করো', { do: 'held' }],
  // notes, lists
  ['note that the library closes at 8', { do: 'note', text: 'the library closes at 8' }], ['take a note buy a stethoscope', { do: 'note', text: 'buy a stethoscope' }], ['kal class nahi hai note karo', { do: 'note', text: 'kal class nahi hai' }], ['কাল ছুটি লিখে রাখো', { do: 'note', text: 'কাল ছুটি' }],
  ['add milk to my to-do list', { do: 'todo', text: 'milk' }], ['add eggs and bread to my list', { do: 'todo', text: 'eggs and bread' }], ['doodh list mein daalo', { do: 'todo', text: 'doodh' }], ['दूध लिस्ट में डालो', { do: 'todo', text: 'दूध' }], ['দুধ লিস্টে যোগ করো', { do: 'todo', text: 'দুধ' }],
  ['what is a linked list', { do: 'unknown' }], ['what to do in darjeeling', { do: 'unknown' }], ['list the planets', { do: 'unknown' }], ['write a poem about rain', { do: 'unknown' }], ['why is the sky blue', { do: 'unknown' }], ['explain how a fridge works', { do: 'unknown' }],
  ['what are my reminders', { do: 'show', what: 'reminders' }], ['mere reminder dikhao', { do: 'show', what: 'reminders' }], ['read my notes', { do: 'show', what: 'notes' }], ['what is on my list', { do: 'show', what: 'todo' }], ['আমার লিস্ট দেখাও', { do: 'show', what: 'todo' }],
  ['good morning', { do: 'brief' }], ['what is my day', { do: 'brief' }], ['aaj ka din kaisa hai', { do: 'brief' }], ['সুপ্রভাত', { do: 'brief' }],
  // the phone itself
  ['turn on the torch', { do: 'torch', on: true }], ['torch band karo', { do: 'torch', on: false }], ['टॉर्च जलाओ', { do: 'torch', on: true }], ['টর্চ বন্ধ করো', { do: 'torch', on: false }], ['flashlight off', { do: 'torch', on: false }], ['torch jalao', { do: 'torch', on: true }],
  ['volume 50', { do: 'volume', to: 50 }], ['turn the volume up', { do: 'volume', by: 1 }], ['awaaz kam karo', { do: 'volume', by: -1 }], ['আওয়াজ বাড়াও', { do: 'volume', by: 1 }], ['mute', { do: 'volume', to: 0 }], ['set volume to thirty percent', { do: 'volume', to: 30 }],
  ['how much battery is left', { do: 'battery' }], ['battery kitni hai', { do: 'battery' }], ['ব্যাটারি কত', { do: 'battery' }], ['open the camera', { do: 'camera' }], ['take a photo', { do: 'camera' }], ['ek photo kheecho', { do: 'camera' }], ['turn on wifi', { do: 'settings', what: 'wifi' }], ['bluetooth on karo', { do: 'settings', what: 'bluetooth' }],
  ['what time is it', { do: 'time' }], ['kitne baje hain', { do: 'time' }], ['কটা বাজে', { do: 'time' }], ["what's the date", { do: 'date' }], ['aaj kya tarikh hai', { do: 'date' }], ['আজ কত তারিখ', { do: 'date' }],
  // sums and units
  ['what is 12 times 8', { do: 'answer', value: '96' }], ['12*8+4', { do: 'answer', value: '100' }], ['15 percent of 240', { do: 'answer', value: '36' }], ['square root of 81', { do: 'answer', value: '9' }], ['12 guna 8 kitna hota hai', { do: 'answer', value: '96' }], ['২৪ ভাগ ৬ কত', { do: 'answer', value: '4' }], ['100 divided by 8', { do: 'answer', value: '12.5' }], ['(3+4)*2^3', { do: 'answer', value: '56' }],
  ['5 / 0', { do: 'answer', kind: 'none' }], ['5 km in miles', { do: 'answer', value: '3.1069', unit: 'mi' }], ['98.6 f to c', { do: 'answer', value: '37', unit: '°C' }], ['70 kg in pounds', { do: 'answer', value: '154.3236', unit: 'lb' }], ['how many cm in 5 feet', { do: 'answer', value: '152.4', unit: 'cm' }], ['one hundred plus twenty five', { do: 'answer', value: '125' }],
  // the PC
  ['on my pc open notepad', { do: 'pc', order: 'open notepad' }], ['open calculator on the computer', { do: 'pc', order: 'open calculator' }], ['pc par notepad kholo', { do: 'pc', order: 'open notepad' }], ['কম্পিউটারে নোটপ্যাড খোলো', { do: 'pc', order: 'open notepad' }], ['पीसी पर क्रोम खोलो', { do: 'pc', order: 'open chrome' }], ['tell my pc to stop', { do: 'pc', order: 'stop' }],
  ['stop', { do: 'stop' }], ['ruko', { do: 'stop' }], ['থামো', { do: 'stop' }], ['what can you do', { do: 'help' }], ['namaste', { do: 'hello' }], ['', { do: 'nothing' }],
  // a second set, written without looking at the rules; what went wrong at first is in here
  ['remind me every day at 8 to take my pill', { do: 'remind', text: 'take my pill', at: D(29, 20), every: 'day' }], ['remind me every monday at 9 am to submit the logbook', { do: 'remind', text: 'submit the logbook', at: D(35, 9), every: 'week' }], ['har roz raat 10 baje dawa ki yaad dilana', { do: 'remind', text: 'dawa', at: D(29, 22), every: 'day' }],
  ["don't let me forget to call papa tonight at 10", { do: 'remind', text: 'call papa', at: D(29, 22) }], ['i have an exam on monday, remind me', { do: 'remind', text: 'i have an exam', at: D(35, 9) }], ['কাল দুপুর দুটোয় ক্লাস মনে করিয়ে দিও', { do: 'remind', text: 'ক্লাস', at: D(30, 14) }],
  ['i need to get up at 5 tomorrow morning', { do: 'alarm', at: D(30, 5) }], ['get me up at 6 am', { do: 'alarm', at: D(30, 6) }], ['আমাকে সকাল সাড়ে ছটায় তুলে দিও', { do: 'alarm', at: D(30, 6, 30) }], ['cancel my alarm', { do: 'clock' }], ['alarm hatao', { do: 'clock' }], ['delete my reminders', { do: 'show', what: 'reminders' }],
  ['timer for two and a half minutes', { do: 'timer', seconds: 150 }], ['saadhe teen minute ka timer', { do: 'timer', seconds: 210 }], ['start a 90 second timer', { do: 'timer', seconds: 90 }],
  ['ring up mummy', { do: 'call', who: 'mummy' }], ['give rahul a call', { do: 'call', who: 'rahul' }], ['মাকে একটা ফোন করো', { do: 'call', who: 'মা' }], ['priya ko bolo main aa raha hoon', { do: 'message', who: 'priya', text: 'main aa raha hoon' }], ['মাকে বলে দাও আমি ভালো আছি', { do: 'message', who: 'মা', text: 'আমি ভালো আছি' }],
  ['phone pe kholo', { do: 'open', app: 'phonepe' }], ['youtube chala do', { do: 'open', app: 'youtube' }], ['phone silent karo', { do: 'settings', what: 'sound' }], ['make it louder', { do: 'volume', by: 1 }], ['volume full', { do: 'volume', to: 100 }], ['একটা গান চালাও', { do: 'search', where: 'youtube', text: 'একটা গান' }],
  ['aaj ka mausam', { do: 'search', where: 'google' }], ['nearest hospital', { do: 'search', where: 'maps', text: 'hospital' }], ['find a pizza place near me', { do: 'search', where: 'maps', text: 'pizza place' }], ['jot down room number 204', { do: 'note', text: 'room number 204' }],
  ['mere list mein pyaaz daal do', { do: 'todo', text: 'pyaaz' }], ['আমার লিস্টে পেঁয়াজ লেখো', { do: 'todo', text: 'পেঁয়াজ' }], ['buy onions add to list', { do: 'todo', text: 'buy onions' }], ['aaj mujhe kya karna hai', { do: 'brief' }], ['আজ আমার কী কী কাজ আছে', { do: 'brief' }], ['good night', { do: 'night' }], ['who are you', { do: 'who' }],
  ['what day is it tomorrow', { do: 'date', at: D(30, 9) }], ['tarikh kya hai', { do: 'date' }], ['what is my pc doing', { do: 'pcstatus' }], ['on the laptop, remind me at 11 pm to save the file', { do: 'pc', order: 'remind me to save the file at 11:00 pm' }], ['pc band karo', { do: 'unknown' }],
  ['remind me at 11 to lock the door', { do: 'remind', text: 'lock the door', at: D(29, 11) }],
  // must not be guessed
  ['book me a flight to delhi', { do: 'unknown' }], ['what is the capital of france', { do: 'unknown' }], ['why is the sky blue', { do: 'unknown' }], ['transfer 500 rupees to rahul', { do: 'unknown' }], ['delete all my photos', { do: 'unknown' }], ['kidney kaise kaam karti hai', { do: 'unknown' }], ['write an essay about india', { do: 'unknown' }],
];
let bad = 0;
const W = require('../web/words.js');
for (const k in W.T) if (W.T[k].length !== 3 || W.T[k].some(x => !x)) { bad++; console.log('WRONG  a text is missing:', k); }
for (const [, , examples] of W.CAN) for (const e of examples) for (const said of e) if (['unknown', 'held'].includes(understand(said, NOW).do)) { bad++; console.log('WRONG  the app offers an example it does not understand:', said); }
if (understand('Message Priya that I am late, sorry!', NOW).text !== 'I am late, sorry') { bad++; console.log('WRONG  a message lost its capitals'); }
for (const [said, want] of T) {
  const got = understand(said, NOW), low = v => typeof v === 'string' ? v.toLowerCase() : v, off = Object.keys(want).filter(k => low(got[k]) !== low(want[k]));
  if (off.length) { bad++; console.log(`WRONG  ${said}\n   got  ${JSON.stringify(got)}${got.at ? ' ' + new Date(got.at).toString().slice(0, 21) : ''}\n   want ${JSON.stringify(want)}${want.at ? ' ' + new Date(want.at).toString().slice(0, 21) : ''}`); }
}
const late = understand('remind me at 5 to call the lab', new Date(2026, 11, 29, 22, 5));
if (late.at !== D(30, 17)) { bad++; console.log('WRONG  at 5, said at ten in the evening:', new Date(late.at)); }
if (understand('set an alarm for 5', new Date(2026, 11, 29, 22, 5)).at !== D(30, 5)) { bad++; console.log('WRONG  an alarm at 5 is in the morning'); }
const F = [['Rahul Das', 'rahul', 1], ['Rahul Das', 'राहुल', 1], ['Rahul Das', 'রাহুল', 1], ['Priya Sen', 'প্রিয়া', 1], ['Priya Sen', 'प्रिया', 1], ['Maa', 'माँ', 1], ['Debashis', 'দেবাশিস', 1], ['Sourav', 'সৌরভ', 1], ['Rahul Das', 'priya', 0], ['Rahul Das', 'das', 1], ['WhatsApp', 'व्हाट्सएप', 1], ['Rakesh', 'rahul', 0], ['Anil', 'sunil', 0]];
for (const [name, said, ok] of F) if (!!fits(name, said) !== !!ok) { bad++; console.log(`WRONG  ${said} / ${name}: ${fits(name, said)} (${latin(said)})`); }
console.log(`${T.length + F.length - bad} of ${T.length + F.length} right`);
process.exit(bad ? 1 : 0);
